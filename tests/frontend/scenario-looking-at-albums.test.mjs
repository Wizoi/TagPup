/**
 * Owner scenario (V48): the family look at the library's albums (docs/plans/albums.md, cut 2; web/tagpup/albums-page.js,
 * album-page.js). The rail's Albums shows the band titled with the library's name, the newest album as a feature tile,
 * the owner's drafts and the shelves; a title with markup shows as text; a cover gone shows the server's fallback; a
 * viewer sees no edit controls; the page of another library asks that library's albums; an album opens to its header in
 * its style, its people and its photos by day, and Slideshow opens. Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock, answer } from "./harness.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const card = (id) => ({ id, thumb: `/api/photo-thumb?id=${id}&v=1`, mtime: 1, media: "photo", title: `Photo ${id}`, name: `IMG_${id}.jpg` });
const MARKUP = "<img src=x onerror=alert(1)>Pier days";
const album = (id, title, extra = {}) => ({ id, title, count: 2, first: "2025-06-12", last: "2025-06-20", published_at: `2026-0${id}-01T10:00:00+00:00`, cover: card(id * 10), live: false, mine: false, ...extra });
const LISTED = {
  shelves: [{ id: 1, name: "Trips", albums: [album(1, "Harbor summer", { last: "2025-08-02", published_at: "2026-09-01T10:00:00+00:00", live: true }), album(2, MARKUP, { cover: card(8) })] },
    { id: 2, name: "Holidays", albums: [] }],
  more: [album(3, "Kite days", { cover: null, last: "2026-04-01", published_at: "2026-03-01T10:00:00+00:00" })],
  drafts: [album(4, "Lantern walk", { mine: true, published: false, visibility: "family", published_at: null, live: true })],
};
const OPENED = {
  id: 1, title: "Harbor summer", description: "Nine days at the cabin.", header_style: "fade", header_y: 30, slideshow: true,
  people_shown: true, download: true, cover: 10, header: 11, count: 3, live: true, mine: true, visibility: "family", published: true,
  shelves: [1], cover_moved: false, header_moved: false, more_people: 0,
  days: [{ day: "2025-06-12", ids: [10, 11] }, { day: "2025-06-14", ids: [12] }],
  people: [{ name: "Tern Holloway", count: 2, person: "People/Tern Holloway", person_id: 5 }],
};
const VIEWER = { success: true, this_pc: false, display_name: "Wren Holloway", role: "viewer", can: ["view"] };
const asked = (url, name) => new URL(url, "http://localhost").searchParams.get(name);

let opened = null;
async function open(t, { library = "birch-lane", hash = "#albums", me = null, listed = LISTED, albums = true } = {}) {
  opened = null;
  const server = new FakeServer()
    .on("/api/databases", { databases: ["birch-lane", "rowan-st"] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/albums/one", (url) => (opened ? opened(url) : OPENED))
    .on(/\/api\/albums(\?|$)/, listed)
    .on("/api/library/cards", (url) => ({ cards: asked(url, "ids").split(",").map(Number).map(card) }));
  if (me) server.on(/\/api\/me(\?|$)/, me);
  const before = (window) => {
    window.localStorage.setItem("tagpup.library", library);
    if (albums) window.localStorage.setItem("tagpup.albums", "shown");
  };
  const ctx = await loadApp("tagpup", { t, url: `http://localhost:8090/${library}/${hash}`, server, before });
  await flush(ctx.window, 10);
  const page = ctx.document.getElementById("albums-page");
  const shown = (element) => ctx.window.getComputedStyle(element).display !== "none";
  return Object.assign(ctx, { page, shown,
    titles: () => [...page.querySelectorAll(".album-card-title")].map((e) => e.textContent),
    press: async (element) => { click(ctx.window, element); await flush(ctx.window, 10); } });
}

describe("Albums, the page", () => {
  test("hidden in a browser that has not turned them on: no rail entry, and #albums opens nothing and asks nothing", async (t) => {
    const ctx = await open(t, { albums: false });
    assert.equal(ctx.page.hidden, true);
    assert.equal(ctx.document.querySelector('.rail [data-rail="albums"]'), null);
    assert.deepEqual(ctx.server.urls().filter((u) => /\/api\/albums/.test(u)), []);
  });

  test("the band names the library; the newest album is the feature; drafts, then the shelves in order", async (t) => {
    const ctx = await open(t);
    assert.equal(ctx.page.hidden, false);
    assert.equal(ctx.document.title, "TagPup - Albums");
    assert.equal(ctx.page.querySelector(".albums-band h1").textContent, "birch-lane");
    assert.equal(ctx.page.querySelector(".albums-band p").textContent, "3 albums on 2 shelves · 1 draft");
    assert.equal(ctx.page.querySelector(".album-feature .album-card-title").textContent, "Harbor summer", "the one published last, not the one taken last");
    assert.deepEqual([...ctx.page.querySelectorAll(".album-shelf > h2")].map((h) => h.firstChild.textContent),
      ["Drafts", "Trips", "Holidays", "More albums"]);
    assert.match(ctx.page.querySelector(".album-drafts").textContent, /only you see these.*Lantern walk/);
    assert.equal(ctx.document.querySelector('.rail [data-rail="albums"]').getAttribute("aria-current"), "page");
    assert.match(ctx.page.querySelector(".album-drafts").textContent, /Live/, "the owner's own draft shows Live");
  });

  test("family see no Live mark: what follows a folder is the owner's to know", async (t) => {
    const ctx = await open(t, { me: VIEWER });
    const marks = [...ctx.page.querySelectorAll(".album-shelf:not(.album-drafts) .album-mark, .album-feature .album-mark")];
    assert.deepEqual(marks.map((m) => m.textContent), []);
  });

  test("a title with markup shows as text", async (t) => {
    const ctx = await open(t);
    assert.ok(ctx.titles().includes(MARKUP));
    assert.equal(ctx.page.querySelectorAll(".album-card-title img").length, 0, "the title was read as markup");
  });

  test("a cover gone shows the server's fallback, and none an album's icon", async (t) => {
    const ctx = await open(t);
    const cover = (title) => [...ctx.page.querySelectorAll(".album-card")].find((c) => c.title === title).querySelector(".album-cover");
    assert.match(cover(MARKUP).querySelector("img").getAttribute("src"), /photo-thumb\?id=8&/, "the server's pick, drawn as it came");
    assert.match(cover("Kite days").querySelector("use").getAttribute("href"), /#album$/);
  });

  test("the admin gets Shelves: a shelf added is sent once, the page read again", async (t) => {
    const ctx = await open(t);
    ctx.server.on("/api/albums/shelves", { changed: 1, id: 3, shelves: [] });
    await ctx.press([...ctx.page.querySelectorAll(".albums-band-actions button")].find((b) => /Shelves/.test(b.textContent)));
    const panel = ctx.page.querySelector(".album-shelves-panel");
    const field = [...panel.querySelectorAll("input")].pop();
    const add = [...panel.querySelectorAll("button")].find((b) => b.textContent === "Add shelf");
    assert.ok(add.disabled, "an empty name is refused as it is typed");
    field.value = "Birthdays";
    field.dispatchEvent(new ctx.window.Event("input"));
    assert.equal(add.disabled, false);
    await ctx.press(add);
    assert.deepEqual(ctx.server.lastBody("/api/albums/shelves"), { op: "create", name: "Birthdays" });
  });

  test("a viewer sees no edit controls", async (t) => {
    const ctx = await open(t, { me: VIEWER, listed: { ...LISTED, drafts: [] } });
    const band = ctx.page.querySelector(".albums-band-actions button");
    assert.equal(ctx.shown(band), false, "Shelves is the admin's");
    const viewing = await open(t, { me: VIEWER, hash: "#albums?album=1" });
    const edit = [...viewing.page.querySelectorAll(".album-owner button")].find((b) => b.textContent === "Edit album");
    assert.ok(!edit || !viewing.shown(edit), "Edit album is the admin's");
  });

  test("the page of another library asks that library's albums", async (t) => {
    const urls = (await open(t, { library: "rowan-st" })).server.urls().filter((u) => /\/api\/albums/.test(u));
    assert.ok(urls.length && urls.every((u) => u.startsWith("/rowan-st/")), JSON.stringify(urls));
  });
});

describe("An album, open", () => {
  test("a cover opens the album: its header in its style, the owner's strip, people, photos by day, and Slideshow", async (t) => {
    const ctx = await open(t);
    await ctx.press(ctx.page.querySelector(".album-feature .album-cover"));
    assert.equal(ctx.window.location.hash, "#albums?album=1");
    assert.equal(ctx.document.querySelector('.rail [data-rail="albums"]').getAttribute("aria-current"), "page", "Albums is current on an album");
    const view = ctx.document.getElementById("album-view");
    assert.equal(view.hidden, false);
    assert.ok(view.querySelector(".album-header").classList.contains("album-fade"));
    assert.equal(view.querySelector(".album-header-img").style.objectPosition, "50% 30%");
    assert.equal(view.querySelector(".album-title").textContent, "Harbor summer");
    assert.match(view.querySelector(".album-owner").textContent, /Family.*Live/);
    assert.equal(view.querySelector(".album-person-name").textContent, "Tern Holloway");
    assert.equal(view.querySelectorAll(".album-day").length, 2);
    assert.equal(view.querySelectorAll(".album-photo").length, 3);
    await ctx.press([...view.querySelectorAll(".album-features button")].find((b) => /Slideshow/.test(b.textContent)));
    assert.ok(ctx.document.querySelector(".slideshow.active"), "Slideshow did not open");
  });

  test("Download asks the album's ZIP of this library once, wears the download arrow, and claims no count", async (t) => {
    const ctx = await open(t, { hash: "#albums?album=1" });
    const clicked = [];
    ctx.window.HTMLAnchorElement.prototype.click = function () { clicked.push(this.getAttribute("href")); };
    const download = [...ctx.page.querySelectorAll(".album-features button")].find((b) => /Download/.test(b.textContent));
    assert.match(download.querySelector("use").getAttribute("href"), /#download$/);
    await ctx.press(download);
    assert.deepEqual(clicked, ["/birch-lane/api/albums/download?id=1"], "one ZIP, made by the server, of this library");
    assert.equal(ctx.server.urls().filter((u) => /\/api\/(video-file|photo-file)/.test(u)).length, 0, "no file asked one by one");
    const said = ctx.document.getElementById("albums-said").textContent;
    assert.match(said, /Download started/);
    assert.doesNotMatch(said, /\d/, "the page cannot know how many arrive");
  });

  test("another album opened whose read fails leaves nothing of the last one live under its address", async (t) => {
    const ctx = await open(t, { hash: "#albums?album=1" });
    const view = ctx.document.getElementById("album-view");
    assert.ok(view.querySelector(".album-features button"));
    opened = () => answer(404, { success: false, error: "There is no such album" });
    ctx.window.location.hash = "#albums?album=2";
    await flush(ctx.window, 10);
    assert.equal(view.querySelectorAll("button").length, 0, "the last album's Download and Edit stayed live");
    assert.equal(ctx.document.getElementById("album-editor").childElementCount, 0);
    assert.match(ctx.document.getElementById("albums-said").textContent, /no such album/);
  });
});
