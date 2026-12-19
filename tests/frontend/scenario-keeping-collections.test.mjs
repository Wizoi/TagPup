/**
 * Owner scenario (V45): a person keeps collections (docs/plans/collections.md, cut 2; web/tagpup/collections-page.js,
 * collections-add.js). The rail's Collections lists their own in this library; one opened shows its folders (one gone
 * marked, with Remove; a folder's photos are its one live entry, never listed again) and the photos added on their own,
 * with Slideshow (all of it, folders' photos too) and Remove (Remove after Show more keeps as many shown). It is shown
 * newest first, or oldest first once asked (the choice kept), under the cloud of the tags and people on its photos: one
 * pressed lists only the photos holding it, folders' too, and Show all lists it all again; Show more pressed while a
 * narrowing is out adds nothing of the list it replaces, and a narrowing whose read fails leaves the page narrowed as drawn. A slow reply for a collection left is not drawn; this PC
 * with no admin account shows the server's sentence; another library's page asks its own. In Browse, the panel says which
 * hold the selection beside its one icon (Collections with a +, the open photo's too), which asks the selection as one
 * checklist: ticked where a collection holds them all, part-ticked where some (left alone unless changed), Favorites a row
 * even before its first heart; a tick adds them all, an untick takes them all out (a selection of 30, 12 in Favorites:
 * all 12 out), the server's counts said; a write refused part way says those done; another folder opened while the list
 * is read asks nothing; rapid clicks ask once; New collection inside adds them. A selection it does not ask about (over
 * 200, or refused: over 5,000) is told the collections' count or why, never that none holds it, and over 200 its
 * checklist starts part-ticked, as not known; the panel asks the light read (names and holding), and with nothing
 * selected asks nothing once the list is known. A
 * folder's Actions menu adds the folder (cut 3): to one picked or a new one, the server's count said, rapid clicks one
 * write; a keyword's view does not offer it. Its slideshow reads the next photos' copies ahead, one after another, at the
 * device's size, so a step shows the large copy at once; playing waits for the next copy; the halves of the screen step
 * and a click on the photo stays in the show; the speed slider sets the seconds a photo and is kept. Each photo, on its
 * tile and in the show, has its own menu to reach the original (owner, 2026-12-16, sending photos to a card printer):
 * Open its folder in TagPup, Download original, Copy link, and at this PC its path; another browser is offered
 * no path; opened in a show that is playing, the show pauses. Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock, advance, answer, openFolder, answerDialogs } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const LIST = /\/api\/collections(\?|$)/;
const KEPT = [
  { id: 1, name: "Harbour summer", count: 2, cover: { id: 7, thumb: "/api/photo-thumb?id=7&v=1", media: "photo" }, holding: 0 },
  { id: 2, name: "Kite days", count: 1, cover: null, holding: 0 },
];
const OPENED = {
  1: { id: 1, name: "Harbour summer", ids: [7, 8], total: 2, held: [7], removable: [7], role: "owner", owner: "Ada Warden", members: 0, favorites: false, added_by: {}, folders: [
    { item: "@pictures/Regatta", folder: "D:\\Pictures\\Regatta", name: "Regatta", count: 1, missing: false, removable: true, added_by: null },
    { item: "@pictures/Old pier", folder: "D:\\Pictures\\Old pier", name: "Old pier", count: 0, missing: true, removable: true, added_by: null }] },
  2: { id: 2, name: "Kite days", ids: [9], total: 1, held: [9], removable: [9], role: "owner", owner: "Ada Warden", members: 0, favorites: false, added_by: {}, folders: [] },
  5: { id: 5, name: "Tide pools", ids: [21, 22, 23, 24, 25], total: 5, held: [21, 22, 23, 24, 25], removable: [], role: "owner", owner: "Ada Warden", members: 0, favorites: false, added_by: {}, folders: [] },
  3: { id: 3, name: "Lantern walk", ids: Array.from({ length: 130 }, (_, i) => 1000 + i), total: 130, held: Array.from({ length: 130 }, (_, i) => 1000 + i), removable: [1000], role: "owner", owner: "Ada Warden", members: 0, favorites: false, added_by: {}, folders: [] },
};
const asked = (url, name) => new URL(url, "http://localhost").searchParams.get(name);
const COAST = { kind: "tag", tag: "Trips/Coast", count: 2, score: 1, source: { kind: "keyword_only", value: "Trips/Coast" } };
const WREN = { kind: "person", person: "id:4", name: "Wren Ashby", tag: "People/Wren Ashby", count: 3, score: 1, source: { kind: "person", value: "People/Wren Ashby" } };
/** A collection whose reply follows what is asked: its order, and the cloud item it is narrowed to. */
OPENED[6] = (url) => {
  const newest = asked(url, "order") === "taken-desc";
  const order = (ids) => (newest ? [...ids].reverse() : ids);
  const among = asked(url, "among") ? order([31, 41]) : null;
  return { id: 6, name: "Cliff walks", ids: order([31, 32, 41]), total: 3, held: order([31, 32]), removable: [], role: "owner",
    owner: "Ada Warden", members: 0, favorites: false, added_by: {}, order: asked(url, "order"), among,
    cloud: { total: 3, items: [WREN, COAST] },
    folders: [{ item: "@pictures/Headland", folder: "D:\\Pictures\\Headland", name: "Headland", count: 1, missing: false, removable: true, added_by: null }] };
};
const cardsOf = (url) => ({ cards: asked(url, "ids").split(",").map(Number)
  .map((id) => ({ id, thumb: `/api/photo-thumb?id=${id}&v=1`, mtime: 1, media: "photo", title: `Photo ${id}`,
    name: `IMG_${id}.jpg`, path: `D:\\Pictures\\Lighthouse\\IMG_${id}.jpg` })) });

async function open(t, { library = "birch-lane", listed = { shared: [], collections: KEPT }, prepare = () => {}, me = null } = {}) {
  const server = new FakeServer();
  if (me) server.on("/api/me", me);
  server
    .on("/api/databases", { databases: ["birch-lane", "rowan-st"] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/collections/photos", (url) => (typeof OPENED[asked(url, "id")] === "function" ? OPENED[asked(url, "id")](url) : OPENED[asked(url, "id")]))
    .on("/api/collections/remove", { removed: 1 })
    .on(LIST, listed)
    .on("/api/library/cards", cardsOf);
  const before = (window) => { window.localStorage.setItem("tagpup.library", library); prepare(window); };
  const ctx = await loadApp("tagpup", { t, url: `http://localhost:8090/${library}/#collections`, server, before });
  await flush(ctx.window, 8);
  const page = ctx.document.getElementById("collections-page");
  const card = (name) => [...page.querySelectorAll(".recent-card")].find((c) => c.querySelector(".recent-name").textContent === name);
  return Object.assign(ctx, { page, card,
    names: () => [...page.querySelectorAll(".recent-name")].map((name) => name.textContent),
    button: (name, words) => [...card(name).querySelectorAll("button")].find((b) => b.textContent === words),
    press: async (element) => { click(ctx.window, element); await flush(ctx.window, 8); },
    title: () => ctx.document.getElementById("collections-title").textContent });
}

describe("Collections, the page", () => {
  test("lists the person's own, opens one to its folders and photos, and shows it as a slideshow", async (t) => {
    const ctx = await open(t);
    assert.deepEqual(ctx.names(), ["Harbour summer", "Kite days"]);
    assert.equal(ctx.document.getElementById("collections-meta").textContent,
      "2 collections · to add photos or a folder, select them in Browse", "with one made, the page said nothing of adding more");
    assert.equal(ctx.document.title, "TagPup - Collections", "every tab of the page read 'TagPup GUI - Folder Tagging & Metadata Editor'");
    assert.ok(!ctx.button("Kite days", "Share").disabled, "Share opens the sheet (scenario-sharing-a-collection)");
    await ctx.press(ctx.card("Harbour summer").querySelector(".recent-cover"));
    assert.equal(ctx.title(), "Harbour summer");
    assert.equal(ctx.document.getElementById("collections-meta").textContent, "2 photos · 2 folders",
      "the head says what the collection holds, under its name");
    assert.equal(ctx.document.getElementById("collections-share").hidden, false, "Share sits in the head beside Slideshow");
    assert.deepEqual(ctx.names(), ["Regatta", "Old pier", "Photo 7"],
      "Photo 8, there through the folder Regatta, was listed flat beside the folder");
    assert.match(ctx.card("Old pier").textContent, /Missing/);
    assert.ok(ctx.card("Old pier").querySelector(".recent-cover").disabled, "a folder gone opens");
    await ctx.press(ctx.button("Photo 7", "Remove"));
    assert.deepEqual(ctx.server.lastBody("/api/collections/remove"), { id: 1, photos: [7] });
    await ctx.press(ctx.button("Old pier", "Remove"));
    assert.deepEqual(ctx.server.lastBody("/api/collections/remove"), { id: 1, item: "@pictures/Old pier" },
      "a folder gone is named as the collection holds it, not by a path the door vets");
    await ctx.press(ctx.document.getElementById("collections-slideshow"));
    const box = ctx.document.querySelector(".slideshow");
    assert.ok(box && box.classList.contains("active"), "Slideshow did not open");
    assert.match(box.querySelector(".slideshow-said").textContent, /Harbour summer · 1 of 2/,
      "the slideshow shows all of it, the folder's photo too");
  });

  test("one open is newest first, oldest first once asked and kept, and narrowed by its cloud to the photos holding a tag", async (t) => {
    const listed = { shared: [], collections: [...KEPT, { id: 6, name: "Cliff walks", count: 3, cover: null }] };
    const ctx = await open(t, { listed });
    const opened = () => ctx.server.urls().filter((url) => url.includes("/api/collections/photos")).at(-1);
    const cloud = () => [...ctx.document.querySelectorAll("#collections-cloud .today-cloud-open")];
    const pill = (words) => [...ctx.document.querySelectorAll("#collections-order button")].find((b) => b.textContent === words);
    await ctx.press(ctx.card("Cliff walks").querySelector(".recent-cover"));
    assert.equal(asked(opened(), "order"), "taken-desc", "newest first unless asked otherwise");
    assert.deepEqual(ctx.names(), ["Headland", "Photo 32", "Photo 31"]);
    assert.equal(pill("Newest first").getAttribute("aria-pressed"), "true");
    assert.equal(ctx.document.getElementById("collections-cloud").hidden, false, "the cloud of its tags and people");
    assert.deepEqual(cloud().map((b) => b.textContent), ["Wren Ashby 3", "Coast 2"], "a person by name, a keyword by its leaf");
    await ctx.press(pill("Oldest first"));
    assert.equal(asked(opened(), "order"), "taken");
    assert.deepEqual(ctx.names(), ["Headland", "Photo 31", "Photo 32"]);
    assert.equal(ctx.window.localStorage.getItem("tagpup.collections.order"), "taken", "the choice kept in this browser");
    await ctx.press(cloud()[1]);
    assert.deepEqual(JSON.parse(asked(opened(), "among")), COAST.source);
    assert.deepEqual(ctx.names(), ["Photo 31", "Photo 41"], "only the photos holding it, the folder's too; no folder tile");
    assert.equal(cloud()[1].getAttribute("aria-pressed"), "true");
    assert.equal(ctx.document.getElementById("collections-cloud-all").textContent, "Only Coast (2) · Show all");
    await ctx.press(ctx.document.getElementById("collections-slideshow"));
    assert.match(ctx.document.querySelector(".slideshow-said").textContent, /Cliff walks · 1 of 2/, "the slideshow shows those alone");
    ctx.document.querySelector(".slideshow-close, .slideshow [aria-label='Close']")?.click();
    await ctx.press(ctx.document.getElementById("collections-cloud-all"));
    assert.equal(asked(opened(), "among"), null);
    assert.deepEqual(ctx.names(), ["Headland", "Photo 31", "Photo 32"], "all of it again");
    await ctx.press(ctx.document.getElementById("collections-back"));
    assert.equal(ctx.document.getElementById("collections-cloud").hidden, true, "no cloud on the list");
  });

  test("Show more pressed while a narrowing is out adds nothing of the old list; a failed one leaves the narrowing drawn", async (t) => {
    const big = (url) => ({ ...OPENED[3], order: asked(url, "order"), cloud: { total: 130, items: [COAST] },
      among: asked(url, "among") ? [1000, 1001] : null });
    const ctx = await open(t, { listed: { shared: [], collections: [{ id: 3, name: "Lantern walk", count: 130, cover: null }] } });
    ctx.server.first("/api/collections/photos", big);
    await ctx.press(ctx.card("Lantern walk").querySelector(".recent-cover"));
    assert.equal(ctx.page.querySelectorAll(".recent-card").length, 60);
    let release, releaseCards;
    const held = new Promise((done) => { release = done; });
    const cardsHeld = new Promise((done) => { releaseCards = done; });
    ctx.server.first("/api/collections/photos", (url) => held.then(() => big(url)));
    ctx.server.first("/api/library/cards", (url) => cardsHeld.then(() => cardsOf(url)));
    click(ctx.window, ctx.document.querySelector("#collections-cloud .today-cloud-open"));
    await flush(ctx.window, 4);
    click(ctx.window, ctx.document.getElementById("collections-more"));
    await flush(ctx.window, 4);
    release();
    await flush(ctx.window, 8);
    releaseCards();
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.names(), ["Photo 1000", "Photo 1001"], "the old list's next page appended under Only Coast");
    ctx.server.first("/api/collections/photos", { success: false, error: "The server is starting." }, { status: 503 });
    await ctx.press(ctx.document.querySelector("#collections-cloud .today-cloud-open"));
    ctx.server.first("/api/collections/photos", big);
    await ctx.press([...ctx.document.querySelectorAll("#collections-order button")].find((b) => b.textContent === "Oldest first"));
    const last = ctx.server.urls().filter((url) => url.includes("/api/collections/photos")).at(-1);
    assert.deepEqual(JSON.parse(asked(last, "among")), COAST.source, "the narrowing drawn is the one kept, not the one that failed");
    assert.deepEqual(ctx.names(), ["Photo 1000", "Photo 1001"]);
  });

  test("its slideshow reads ahead at the device's size, waits for the next copy, steps by the halves and keeps its speed", async (t) => {
    const copies = [];   // every copy the show asks for (jsdom loads none: the test says when one has loaded)
    const prepare = (window) => {
      const Real = window.Image;
      window.Image = function Image() { const img = new Real(); copies.push(img); return img; };
    };
    const ctx = await open(t, { prepare, listed: { shared: [], collections: [...KEPT, { id: 5, name: "Tide pools", count: 5, cover: null }] } });
    const asked = () => copies.map((img) => Number(new URL(img.src, "http://localhost").searchParams.get("id")));
    const loaded = async (id) => {
      const img = copies.find((each) => each.src.includes(`id=${id}&`));
      assert.ok(img, `the copy of ${id} was not asked for; asked: ${asked()}`);
      Object.defineProperty(img, "naturalWidth", { value: 1280 });
      Object.defineProperty(img, "complete", { value: true });
      img.dispatchEvent(new ctx.window.Event("load"));
      await flush(ctx.window, 8);
    };
    const box = () => ctx.document.querySelector(".slideshow");
    const said = () => box().querySelector(".slideshow-said").textContent;
    const picture = () => box().querySelector(".slideshow-pic img");
    await ctx.press(ctx.card("Tide pools").querySelector(".recent-cover"));
    await ctx.press(ctx.document.getElementById("collections-slideshow"));
    assert.equal(said(), "Tide pools · 1 of 5");
    assert.match(picture().src, /photo-thumb/, "the first photo's thumbnail while its copy loads");
    assert.deepEqual(asked(), [21, 22], "the shown photo's copy, and the next one's at once");
    assert.ok(copies.every((img) => img.src.includes("size=1280")), "a copy not at the device's size: " + copies.map((img) => img.src));
    await loaded(21);
    assert.match(picture().src, /photo-file\?id=21&size=1280/, "the copy took the thumbnail's place once loaded");
    await loaded(22);
    await loaded(23);
    await loaded(24);
    assert.deepEqual(asked(), [21, 22, 23, 24, 25], "three ahead and the one before, one after another, the next first");

    click(ctx.window, picture());
    await flush(ctx.window, 4);
    assert.ok(box().classList.contains("active"), "a click on the photo left the slideshow");
    await ctx.press(box().querySelector(".slideshow-next"));
    assert.equal(said(), "Tide pools · 2 of 5");
    assert.match(picture().src, /photo-file\?id=22&size=1280/, "a step showed the thumbnail of a copy already read");
    await ctx.press(box().querySelector(".slideshow-prev"));
    assert.equal(said(), "Tide pools · 1 of 5", "the left half steps back");

    const speed = box().querySelector(".slideshow-speed");
    speed.value = "3";
    speed.dispatchEvent(new ctx.window.Event("input", { bubbles: true }));
    assert.equal(ctx.window.localStorage.getItem("tagpup.slideshowSeconds"), "3", "the speed is not kept");
    assert.equal(box().querySelector(".slideshow-pace-said").textContent, "3 s a photo");
    await advance(ctx.window, 3000);
    assert.equal(said(), "Tide pools · 2 of 5", "the chosen speed did not turn it");
    await advance(ctx.window, 3000);
    await advance(ctx.window, 3000);
    assert.equal(said(), "Tide pools · 4 of 5");
    await advance(ctx.window, 3000);
    assert.equal(said(), "Tide pools · 4 of 5", "it turned to a photo whose copy has not loaded");
    await loaded(25);
    assert.equal(said(), "Tide pools · 5 of 5", "the next came once its copy had loaded");
    assert.match(picture().src, /photo-file\?id=25&size=1280/);
    await ctx.press(box().querySelector(".slideshow-close"));
    assert.ok(!box().classList.contains("active"), "Close left it open");
  });

  test("its slideshow stepped on quickly reads ahead only around the photo it stops on", async (t) => {
    const copies = [];
    const prepare = (window) => {
      const Real = window.Image;
      window.Image = function Image() { const img = new Real(); copies.push(img); return img; };
    };
    const ctx = await open(t, { prepare, listed: { shared: [], collections: [...KEPT, { id: 3, name: "Lantern walk", count: 130, cover: null }] } });
    const idOf = (img) => Number(new URL(img.src, "http://localhost").searchParams.get("id"));
    const answerAll = async () => {
      for (let round = 0; round < 10; round++) {
        const waiting = copies.filter((img) => !img.complete);
        if (!waiting.length) return;
        for (const img of waiting) {
          Object.defineProperty(img, "naturalWidth", { value: 1280 });
          Object.defineProperty(img, "complete", { value: true });
          img.dispatchEvent(new ctx.window.Event("load"));
        }
        await flush(ctx.window, 8);
      }
    };
    await ctx.press(ctx.card("Lantern walk").querySelector(".recent-cover"));
    await ctx.press(ctx.document.getElementById("collections-slideshow"));
    const box = ctx.document.querySelector(".slideshow");
    await ctx.press(box.querySelector(".slideshow-pause"));
    for (let step = 0; step < 20; step++) await ctx.press(box.querySelector(".slideshow-next"));
    assert.equal(box.querySelector(".slideshow-said").textContent, "Lantern walk · 21 of 130");
    const before = copies.length;
    await answerAll();
    const later = copies.slice(before).map(idOf);
    assert.deepEqual(later.filter((id) => id < 1019 || id > 1023), [],
      "photos stepped past went on asking for copies around them: " + later);
  });

  test("deleting Favorites says every photo in it is no longer a favorite, and the hearts are read again", async (t) => {
    const favorites = { id: 4, name: "Favorites", count: 3, cover: null, favorites: true };
    const ctx = await open(t, { listed: { shared: [], collections: [favorites, ...KEPT] } });
    ctx.server.first("/api/collections/delete", { changed: 1 });
    const dialogs = answerDialogs(ctx, () => true);
    await ctx.press(ctx.button("Favorites", "Delete"));
    assert.match(dialogs.asked[0].text, /Every photo in it is no longer a favorite\./);
    assert.deepEqual(ctx.server.lastBody("/api/collections/delete"), { id: 4 });
    await ctx.press(ctx.button("Kite days", "Delete"));
    assert.doesNotMatch(dialogs.asked[1].text, /favorite/, "another collection's question");
  });

  test("Remove after Show more keeps as many photos shown", async (t) => {
    const ctx = await open(t, { listed: { shared: [], collections: [...KEPT, { id: 3, name: "Lantern walk", count: 130, cover: null }] } });
    await ctx.press(ctx.card("Lantern walk").querySelector(".recent-cover"));
    await ctx.press(ctx.document.getElementById("collections-more"));
    assert.equal(ctx.names().length, 120);
    await ctx.press(ctx.button("Photo 1000", "Remove"));
    assert.deepEqual(ctx.server.lastBody("/api/collections/remove"), { id: 3, photos: [1000] });
    assert.equal(ctx.names().length, 120, "drawn again from the top, its first page alone");
    assert.equal(ctx.document.getElementById("collections-more").hidden, false);
  });

  test("rapid switches between collections draw only the last one asked", async (t) => {
    const ctx = await open(t);
    let release;
    const slow = new Promise((resolve) => { release = resolve; });
    ctx.server.first("/api/collections/photos?id=1", () => slow.then(() => OPENED[1]));
    await ctx.press(ctx.card("Harbour summer").querySelector(".recent-cover"));
    await ctx.press(ctx.document.getElementById("collections-back"));
    await ctx.press(ctx.card("Kite days").querySelector(".recent-cover"));
    release();
    await flush(ctx.window, 8);
    assert.equal(ctx.title(), "Kite days");
    assert.deepEqual(ctx.names(), ["Photo 9"], "the slower reply was drawn over the last");
  });

  test("a Show more answered after Back to the list draws no photo over the list", async (t) => {
    const ctx = await open(t, { listed: { shared: [], collections: [...KEPT, { id: 3, name: "Lantern walk", count: 130, cover: null }] } });
    await ctx.press(ctx.card("Lantern walk").querySelector(".recent-cover"));
    let release;
    const slow = new Promise((resolve) => { release = resolve; });
    ctx.server.first("/api/library/cards", (url) => slow.then(() => cardsOf(url)));
    click(ctx.window, ctx.document.getElementById("collections-more"));
    await flush(ctx.window, 4);
    await ctx.press(ctx.document.getElementById("collections-back"));
    const listed = ctx.names();
    release();
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.names(), listed, "the late photos were drawn over the list");
  });

  test("this PC with no admin account says the server's sentence as it is", async (t) => {
    const refused = "Make an admin account first: collections are kept for a person.";
    const ctx = await open(t, { listed: () => answer(400, { success: false, error: refused }) });
    assert.equal(ctx.document.getElementById("collections-said").textContent, refused);
    assert.deepEqual(ctx.names(), []);
  });

  test("the page of another library asks that library's collections", async (t) => {
    const lists = (await open(t, { library: "rowan-st" })).server.urls().filter((u) => LIST.test(u));
    assert.ok(lists.length && lists.every((u) => u.startsWith("/rowan-st/")), JSON.stringify(lists));
  });
});

describe("Collections, a photo's own menu", () => {
  const items = (ctx) => [...ctx.document.querySelectorAll(".photo-menu-list .photo-menu-item")];
  const words = (ctx) => items(ctx).map((each) => each.textContent);
  const itemSaying = (ctx, text) => items(ctx).find((each) => each.textContent === text);
  const clipboard = (copied) => (window) => {
    Object.defineProperty(window, "isSecureContext", { value: true });
    Object.defineProperty(window.navigator, "clipboard", { value: { writeText: async (text) => { copied.push(text); } } });
  };

  test("a photo's tile offers its folder in TagPup first, then its original, a link and its path", async (t) => {
    const copied = [];
    const ctx = await open(t, { prepare: clipboard(copied) });
    await ctx.press(ctx.card("Harbour summer").querySelector(".recent-cover"));
    assert.equal(ctx.card("Regatta").querySelector(".photo-menu-button"), null, "a folder's tile is not a photo");
    await ctx.press(ctx.card("Photo 7").querySelector(".photo-menu-button"));
    assert.deepEqual(words(ctx), ["Open its folder in TagPup", "Download original", "Copy link to the image", "Copy file path"],
      "the folder in TagPup first, and no File Explorer (owner, 2026-12-16)");
    const download = itemSaying(ctx, "Download original");
    assert.match(download.getAttribute("href"), /\/api\/photo-file\?id=7&v=1$/, "the original is the file itself, at no size");
    assert.equal(download.getAttribute("download"), "IMG_7.jpg", "saved under its own name");
    await ctx.press(itemSaying(ctx, "Copy link to the image"));
    assert.match(copied.at(-1), /^http:\/\/localhost:8090\/birch-lane\/api\/photo-file\?id=7&v=1$/, "a whole address, of this library");
    assert.equal(ctx.document.querySelector(".photo-menu-list").textContent.includes("Link copied"), true, "the copy did not say so");
    await advance(ctx.window, 1300);
    assert.equal(ctx.document.querySelector(".photo-menu-list"), null, "the menu stayed open after the copy said so");
    await ctx.press(ctx.card("Photo 7").querySelector(".photo-menu-button"));
    await ctx.press(itemSaying(ctx, "Copy file path"));
    assert.equal(copied.at(-1), "D:\\Pictures\\Lighthouse\\IMG_7.jpg");
    await advance(ctx.window, 1300);
    await ctx.press(ctx.card("Photo 7").querySelector(".photo-menu-button"));
    ctx.document.body.dispatchEvent(new ctx.window.MouseEvent("mousedown", { bubbles: true }));
    assert.equal(ctx.document.querySelector(".photo-menu-list"), null, "a click elsewhere left the menu open");
    await ctx.press(ctx.card("Photo 7").querySelector(".photo-menu-button"));
    await ctx.press(itemSaying(ctx, "Open its folder in TagPup"));
    assert.ok(ctx.page.hidden, "Collections stayed open over the folder");
    assert.match(decodeURIComponent(ctx.window.location.search), /Lighthouse/, "the folder's view did not open: " + ctx.window.location.search);
  });

  test("at another browser's door it offers the original and a link, never this PC's path", async (t) => {
    const ctx = await open(t, { me: { success: true, this_pc: false, role: "viewer", can: ["view"], who: { name: "Tern Holloway" } } });
    await ctx.press(ctx.card("Harbour summer").querySelector(".recent-cover"));
    await ctx.press(ctx.card("Photo 7").querySelector(".photo-menu-button"));
    assert.deepEqual(words(ctx), ["Open its folder in TagPup", "Download original", "Copy link to the image"]);
  });

  test("in the slideshow the photo shown has the menu; opening it pauses the show", async (t) => {
    const ctx = await open(t, { listed: { shared: [], collections: [...KEPT, { id: 5, name: "Tide pools", count: 5, cover: null }] } });
    await ctx.press(ctx.card("Tide pools").querySelector(".recent-cover"));
    await ctx.press(ctx.document.getElementById("collections-slideshow"));
    const box = ctx.document.querySelector(".slideshow");
    assert.equal(box.querySelector(".slideshow-pause").textContent, "Pause");
    await ctx.press(box.querySelector(".slideshow-menu .photo-menu-button"));
    assert.equal(box.querySelector(".slideshow-pause").textContent, "Play", "the show played on under its menu");
    assert.match(box.querySelector(".photo-menu-item[href]").getAttribute("href"), /photo-file\?id=21&v=1$/);
    await advance(ctx.window, 30000);
    assert.match(box.querySelector(".slideshow-said").textContent, /1 of 5/, "the photo changed under its menu");
    assert.ok(box.querySelector(".photo-menu-list"), "the menu closed by itself");
  });
});

describe("Collections, the panel's one checklist on a selection", () => {
  afterEach(() => assert.deepEqual(pageErrors(), [], "the page raised an error"));

  const HARBOUR_AND_KITE = [{ id: 1, name: "Harbour summer", photos: [12] }, { id: 2, name: "Kite days", photos: [] }];

  /**
   * The person's collections kept by the fake server as the service keeps them: each `{id, name, photos, folders,
   * favorites}` (`folders` the photos it holds under a folder item). The light read counts `holding` and `in_folders` of
   * the photos asked; add, remove and favorite change them and answer the server's counts (a photo under a folder item
   * stays when taken out as a photo, remove's `stay` counting those); favorite makes Favorites on its first heart.
   */
  function keepCollections(ctx, given) {
    const all = given.map((kept) => ({ ...kept, photos: new Set(kept.photos || []), folders: new Set(kept.folders || []) }));
    const has = (kept, id) => kept.photos.has(id) || kept.folders.has(id);
    const change = (kept, ids, on) => {
      const before = kept.photos.size;
      ids.forEach((id) => (on ? kept.photos.add(id) : kept.photos.delete(id)));
      return Math.abs(kept.photos.size - before);
    };
    const favorites = () => all.find((kept) => kept.favorites);
    ctx.server.first(LIST, (url) => {
      const photos = (asked(url, "photos") || "").split(",").filter(Boolean).map(Number);
      return { shared: [], collections: all.map((kept) => ({ id: kept.id, name: kept.name, favorites: Boolean(kept.favorites),
        holding: photos.filter((id) => has(kept, id)).length, in_folders: photos.filter((id) => kept.folders.has(id)).length })) };
    });
    ctx.server.first("/api/collections/add", (url, body) => ({ added: change(all.find((kept) => kept.id === body.id), body.photos, true) }));
    ctx.server.first("/api/collections/remove", (url, body) => {
      const kept = all.find((each) => each.id === body.id);
      return { removed: change(kept, body.photos, false), stay: body.photos.filter((id) => kept.folders.has(id)).length };
    });
    ctx.server.first("/api/collections/create", (url, body) => {
      all.push({ id: 3, name: body.name, photos: new Set(), folders: new Set() });
      return { id: 3, name: body.name, changed: 1 };
    });
    ctx.server.first("/api/collections/favorite", (url, body) => {
      if (!favorites()) all.unshift({ id: 9, name: "Favorites", favorites: true, photos: new Set(), folders: new Set() });
      const changed = change(favorites(), body.ids, body.on);
      return { changed, hearted: body.ids.filter((id) => has(favorites(), id)) };
    });
    // After the write's, so that it is tried first: "/api/collections/favorite" is in the read's address too.
    ctx.server.first(/\/api\/collections\/favorites\?/, (url) => ({ hearted: asked(url, "ids").split(",").map(Number)
      .filter((id) => favorites() && has(favorites(), id)) }));
    return all;
  }

  async function view(t, answerWith, { ids, selectAll = false, select = [12, 14], collections = HARBOUR_AND_KITE } = {}) {
    const ctx = await loadViewPage(t, { search: "?view=all", ...(ids ? { ids } : {}) });
    keepCollections(ctx, collections);
    ctx.writes = () => ctx.server.calls.filter((call) => call.method === "POST" && /\/api\/collections\/(add|remove|favorite)$/.test(call.url))
      .map((call) => [call.url.split("/").pop(), call.body]);
    ctx.said = () => ctx.document.getElementById("selection-collections-said").textContent;
    ctx.icon = ctx.document.getElementById("btn-collections-collect");
    ctx.dialogs.answer = answerWith;
    ctx.module("favorite.js").forgetHearts();   // the hearts drawn before the test's collections: read again from them
    if (selectAll) ctx.document.getElementById("select-all-thumbnails").click();
    else for (const id of select) click(ctx.window, ctx.cardById(id).querySelector(".thumbnail-checkbox"));
    await ctx.settle(400);
    return ctx;
  }
  const many = (count) => Array.from({ length: count }, (_, i) => i + 1);
  const lists = (ctx) => ctx.server.urls().filter((u) => LIST.test(u));
  /** The checklist open: each box [value, name, "all" | "some" | "none", held, note]. */
  const boxes = (ctx) => [...ctx.document.querySelectorAll(".collection-checklist input[type=checkbox]")].map((box) => {
    const row = box.closest("label");
    return [box.value, row.querySelector("span").textContent, box.indeterminate ? "some" : box.checked ? "all" : "none",
      box.disabled, row.querySelector(".collection-checklist-note")?.textContent ?? ""];
  });
  const checklists = (ctx) => ctx.dialogs.asked.filter((q) => q.title === "Collections");

  test("one icon, Collections with a +, is the panel's only control and the open photo's Add to collections", async (t) => {
    const ctx = await view(t, () => null);
    for (const button of [ctx.icon, ctx.document.getElementById("btn-photo-collect")]) {
      assert.equal(button.querySelector("use").getAttribute("href"), "common/icons/icons.svg#collection-add");
      assert.equal(button.getAttribute("aria-label"), "Add to collections");
      assert.equal(button.textContent.trim(), "", "an icon, not words");
    }
    assert.deepEqual([...ctx.document.querySelectorAll("#selection-collections button")].map((b) => b.id), ["btn-collections-collect"]);
    assert.equal(ctx.said(), "In Harbour summer (1).", "the panel says which hold the selection, beside the icon");
  });

  test("a selection of 30, 12 in Favorites: unticked, all 12 out, the server's count said, the hearts read again", async (t) => {
    const ctx = await view(t, (question) => {
      if (question.title !== "Collections") return true;
      ctx.opened = boxes(ctx);
      question.tick("9");   // part-ticked: a click ticks it ...
      question.tick("9");   // ... and the next unticks it
      return "save";
    }, { ids: many(30), selectAll: true, collections: [{ id: 9, name: "Favorites", favorites: true, photos: many(12) },
      { id: 1, name: "Harbour summer", photos: many(30) }, { id: 2, name: "Kite days", photos: [] }] });
    const heartOf = (id) => ctx.cardById(id).querySelector(".thumbnail-heart");
    assert.ok(heartOf(3).classList.contains("hearted"));
    assert.equal(ctx.said(), "In Favorites (12), Harbour summer.");
    click(ctx.window, ctx.icon);
    await ctx.settle(400);
    assert.deepEqual(ctx.opened, [["9", "Favorites", "some", false, ""], ["1", "Harbour summer", "all", false, ""],
      ["2", "Kite days", "none", false, ""]]);
    assert.deepEqual(ctx.writes(), [["favorite", { ids: many(30), on: false }]], "one write, Favorites alone");
    assert.equal(ctx.said(), "Removed 12 from Favorites.", "the server's count, not the 30 sent");
    assert.ok(!heartOf(3).classList.contains("hearted"), "the hearts kept what they were before the write");
  });

  test("a part-ticked row left alone changes nothing; a ticked one unticked takes them all out, an unticked one ticked adds them all", async (t) => {
    const ctx = await view(t, (question) => {
      if (question.title !== "Collections") return true;
      for (let n = 0; n < 3; n++) question.tick("1");   // part, all, none, and part again: left as it was
      question.tick("9");
      question.tick("2");
      return "save";
    }, { collections: [{ id: 9, name: "Favorites", favorites: true, photos: [12, 14] }, { id: 1, name: "Harbour summer", photos: [12] },
      { id: 2, name: "Kite days", photos: [] }] });
    click(ctx.window, ctx.icon);
    await ctx.settle(400);
    assert.deepEqual(ctx.writes(), [["favorite", { ids: [12, 14], on: false }], ["add", { id: 2, photos: [12, 14] }]]);
    assert.equal(ctx.said(), "Removed 2 from Favorites. Added 2 to Kite days.");
  });

  test("Favorites is a row before the first heart made it, and its tick makes it", async (t) => {
    const ctx = await view(t, (question) => {
      if (question.title !== "Collections") return true;
      ctx.opened = boxes(ctx);
      question.tick("favorites");
      return "save";
    });
    click(ctx.window, ctx.icon);
    await ctx.settle(400);
    assert.deepEqual(ctx.opened.map(([value, name, held]) => [value, name, held]),
      [["favorites", "Favorites", "none"], ["1", "Harbour summer", "some"], ["2", "Kite days", "none"]]);
    assert.deepEqual(ctx.writes(), [["favorite", { ids: [12, 14], on: true }]]);
    assert.equal(ctx.said(), "Added 2 to Favorites.");
    assert.ok(ctx.cardById(14).querySelector(".thumbnail-heart").classList.contains("hearted"));
  });

  test("a write refused part way says the writes done and the server's sentence", async (t) => {
    const ctx = await view(t, (question) => {
      if (question.title !== "Collections") return true;
      question.tick("1");
      question.tick("1");
      question.tick("2");
      return "save";
    });
    ctx.server.first("/api/collections/add", () => answer(400, { error: "Kite days is full." }));
    click(ctx.window, ctx.icon);
    await ctx.settle(400);
    assert.deepEqual(ctx.writes(), [["remove", { id: 1, photos: [12, 14] }], ["add", { id: 2, photos: [12, 14] }]]);
    assert.equal(ctx.said(), "Removed 1 from Harbour summer. Kite days is full.");
    assert.ok(ctx.document.getElementById("selection-collections-said").classList.contains("problem"));
  });

  test("one holding them all through a folder is ticked and held; one holding some that way says how many stay", async (t) => {
    const ctx = await view(t, (question) => {
      if (question.title !== "Collections") return true;
      ctx.opened = boxes(ctx);
      question.tick("2");
      return "save";
    }, { collections: [{ id: 1, name: "Harbour summer", folders: [12, 14] }, { id: 2, name: "Kite days", photos: [14], folders: [12] }] });
    click(ctx.window, ctx.icon);
    await ctx.settle(400);
    assert.deepEqual(ctx.opened.slice(1), [["1", "Harbour summer", "all", true, "through a folder"],
      ["2", "Kite days", "all", false, "1 through a folder"]]);
    assert.deepEqual(ctx.writes(), [["remove", { id: 2, photos: [12, 14] }]]);
    assert.equal(ctx.said(), "Removed 1 from Kite days. 1 stay, through a folder in Kite days.");
  });

  test("250 selected, a part-ticked row (not known) unticked: the server's count of those staying through a folder is said", async (t) => {
    const ctx = await view(t, (question) => {
      if (question.title !== "Collections") return true;
      question.tick("1");
      question.tick("1");
      return "save";
    }, { ids: many(250), selectAll: true, collections: [{ id: 1, name: "Harbour summer", photos: many(100),
      folders: many(250).slice(200) }] });
    const hearts = () => ctx.server.urls().filter((u) => u.includes("/api/collections/favorites?")).length;
    const before = hearts();
    click(ctx.window, ctx.icon);
    await ctx.settle(400);
    assert.deepEqual(ctx.writes(), [["remove", { id: 1, photos: many(250) }]]);
    assert.equal(hearts(), before, "the hearts read again though Favorites was not written");
    assert.equal(ctx.said(), "Removed 100 from Harbour summer. 50 stay, through a folder in Harbour summer.",
      "it said nothing of the 50 the folder keeps in it");
  });

  test("a card's heart being saved and the checklist's Favorites for the same photo: one write, and the checklist says so", async (t) => {
    const ctx = await view(t, (question) => {
      if (question.title !== "Collections") return true;
      question.tick("9");
      return "save";
    }, { collections: [{ id: 9, name: "Favorites", favorites: true, photos: [] }, ...HARBOUR_AND_KITE] });
    const releases = [];
    ctx.server.first(/\/api\/collections\/favorite$/, (url, body) =>
      new Promise((resolve) => releases.push(() => resolve({ changed: body.ids.length, hearted: body.ids }))));
    click(ctx.window, ctx.cardById(12).querySelector(".thumbnail-heart"));
    await ctx.settle(60);
    click(ctx.window, ctx.icon);
    await ctx.settle(400);
    assert.deepEqual(ctx.writes(), [["favorite", { ids: [12], on: true }]], "the checklist's write sent beside the heart's");
    assert.equal(ctx.said(), "A heart of one of these is still being saved: try again in a moment.");
    releases.forEach((release) => release());
    await ctx.settle(60);
    assert.ok(ctx.cardById(12).querySelector(".thumbnail-heart").classList.contains("hearted"));
  });

  test("rapid clicks on the icon ask once; New collection inside makes one, ticked, and Save adds the selection", async (t) => {
    const ctx = await view(t, (question) => {
      if (question.kind === "name") return "Lantern walk";
      if (question.title !== "Collections") return true;
      return question.checks.length === 3 ? "new" : "save";
    });
    for (let n = 0; n < 4; n++) click(ctx.window, ctx.icon);
    await ctx.settle(400);
    assert.equal(checklists(ctx).length, 2, "asked once, and again after New collection");
    assert.deepEqual(checklists(ctx)[1].checks.at(-1), ["3", "Lantern walk", true, false]);
    assert.deepEqual(ctx.server.calls.filter((call) => call.url.includes("/api/collections/create")).map((call) => call.body), [{ name: "Lantern walk" }]);
    assert.deepEqual(ctx.writes(), [["add", { id: 3, photos: [12, 14] }]]);
    assert.equal(ctx.said(), "Added 2 to Lantern walk.");
  });

  test("another folder opened while the list is read: nothing asked, nothing written", async (t) => {
    const releases = [];
    const ctx = await view(t, (question) => (question.title === "Collections" ? "save" : true));
    const listed = { shared: [], collections: [{ id: 1, name: "Harbour summer", holding: 2, in_folders: 0 }] };
    ctx.server.first(LIST, () => new Promise((resolve) => releases.push(() => resolve(listed))));
    click(ctx.window, ctx.icon);
    await ctx.settle(60);
    await ctx.module("library-view.js").openLibraryView({ kind: "folder", value: "D:\\Pictures\\Regatta", recursive: true });
    await ctx.settle(60);
    assert.ok(releases.length >= 1, "the checklist's list was not asked");
    releases.forEach((release) => release());
    await ctx.settle(400);
    assert.equal(checklists(ctx).length, 0, "the checklist of the view left was asked");
    assert.deepEqual(ctx.writes(), []);
  });

  test("a selection of more than 200 is asked as not known: every row part-ticked, a tick adds them all", async (t) => {
    const ctx = await view(t, (question) => {
      if (question.title !== "Collections") return true;
      ctx.opened = boxes(ctx);
      question.tick("2");
      return "save";
    }, { ids: many(300), selectAll: true });
    assert.equal(ctx.said(), "2 collections.");
    click(ctx.window, ctx.icon);
    await ctx.settle(400);
    assert.ok(lists(ctx).every((u) => !/photos=\d/.test(u)), "300 ids asked about: " + lists(ctx).at(-1));
    assert.deepEqual(ctx.opened.map(([value, , held]) => [value, held]), [["favorites", "none"], ["1", "some"], ["2", "some"]]);
    assert.match(checklists(ctx)[0].text, /^Which collections hold these 300 photos is not known/);
    assert.deepEqual(ctx.writes(), [["add", { id: 2, photos: many(300) }]]);
    assert.equal(ctx.said(), "Added 300 to Kite days.");
  });

  test("with nothing selected it says how many collections there are, nothing of holding, and asks nothing", async (t) => {
    const ctx = await view(t, () => true);
    assert.ok(lists(ctx).length && lists(ctx).every((u) => u.includes("photos=")), "the panel's light read: " + lists(ctx));
    const before = lists(ctx).length;
    for (const id of [12, 14]) click(ctx.window, ctx.cardById(id).querySelector(".thumbnail-checkbox"));
    await ctx.settle(400);
    assert.equal(ctx.said(), "2 collections.");
    assert.equal(lists(ctx).length, before, "asked again with nothing selected, the list known");
  });

  test("a selection of more than 5,000 is told why it cannot be sent, not that none holds it", async (t) => {
    const ctx = await view(t, () => true, { ids: many(6000), selectAll: true });
    assert.equal(ctx.said(), "Select up to 5,000 photos at a time (6,000 are selected).");
    assert.ok(!ctx.document.getElementById("selection-collections-said").classList.contains("problem"), "said as a failure");
  });
});

describe("Collections, adding a folder from its Actions menu", () => {
  afterEach(() => assert.deepEqual(pageErrors(), [], "the page raised an error"));
  const FOLDER = "D:\\Pictures\\Regatta";

  async function folderView(t, answerWith, search = `?view=folder&value=${encodeURIComponent(FOLDER)}&recursive=1`, { added = 1, ...page } = {}) {
    const ctx = await loadViewPage(t, { search, ...page });
    ctx.server.first("/api/collections/add", () => ({ added }));
    ctx.server.first("/api/collections/create", (url, body) => ({ id: 3, name: body.name, changed: 1 }));
    ctx.server.first(LIST, () => ({ shared: [], collections: KEPT.map(({ id, name }) => ({ id, name, holding: 0 })) }));
    ctx.adds = () => ctx.server.calls.filter((call) => call.url.includes("/api/collections/add")).map((call) => call.body);
    ctx.item = ctx.document.getElementById("btn-collect-folder");
    ctx.dialogs.answer = answerWith;
    await ctx.settle(100);
    return ctx;
  }

  test("adds the folder to the one picked, once however fast the clicks, and says the server's count", async (t) => {
    const ctx = await folderView(t, (question) => (question.title === "Add this folder to a collection" ? "2" : true));
    assert.ok(!ctx.item.hidden && !ctx.item.classList.contains("hidden") && !ctx.item.disabled, "a folder's view does not offer it");
    for (let n = 0; n < 4; n++) ctx.item.click();
    await ctx.settle(100);
    assert.equal(ctx.dialogs.asked.filter((q) => q.title === "Add this folder to a collection").length, 1);
    assert.deepEqual(ctx.adds(), [{ id: 2, folder: FOLDER }]);
    assert.equal(ctx.document.getElementById("status-text").textContent, "Added this folder to Kite days.");
  });

  test("a collection that held the folder says so", async (t) => {
    const ctx = await folderView(t, (question) => (question.title === "Add this folder to a collection" ? "2" : true), undefined, { added: 0 });
    ctx.item.click();
    await ctx.settle(100);
    assert.equal(ctx.document.getElementById("status-text").textContent, "Kite days already has this folder.");
  });

  test("a disk folder the library holds offers it; one only looked at has it disabled", async (t) => {
    const DISK = "E:\\Elsewhere\\Holiday";
    const open = async (membership) => {
      const ctx = await folderView(t, () => true, "", { membership });
      await openFolder(ctx, DISK);
      await ctx.settle(100);
      return ctx;
    };
    const held = await open({ folder: DISK, mark: "in_library", photos_held: 2 });
    assert.ok(!held.item.classList.contains("hidden") && !held.item.disabled, "a disk folder the library holds does not offer it");
    const looked = await open({ folder: DISK, mark: "disk_only", photos_held: 0 });
    assert.ok(looked.item.disabled, "a folder only looked at is offered it");
  });

  test("New collection makes one and adds the folder to it", async (t) => {
    const ctx = await folderView(t, (question) => (question.kind === "name" ? "Lantern walk" : "new"));
    ctx.item.click();
    await ctx.settle(100);
    assert.deepEqual(ctx.server.lastBody("/api/collections/create"), { name: "Lantern walk" });
    assert.deepEqual(ctx.adds(), [{ id: 3, folder: FOLDER }]);
  });

  test("a keyword's view does not offer it", async (t) => {
    const ctx = await folderView(t, () => true, "?view=keyword&value=Trips");
    assert.ok(ctx.item.classList.contains("hidden"), "offered on a view with no folder");
  });
});

describe("Publish as album on a folder", () => {
  afterEach(() => assert.deepEqual(pageErrors(), [], "the page raised an error"));
  const FOLDER = "D:\\Pictures\\2024\\Christmas";

  async function publishView(t, names, shown = true) {
    const ctx = await loadViewPage(t, { search: `?view=folder&value=${encodeURIComponent(FOLDER)}&recursive=1`, before: shown ? (window) => window.localStorage.setItem("tagpup.albums", "shown") : undefined });
    ctx.server.first(LIST, () => ({ shared: [], collections: names.map((name, at) => ({ id: at + 1, name, holding: 0 })) }));
    ctx.server.first("/api/collections/create", (url, body) => ({ id: 9, name: body.name, changed: 1 }));
    ctx.server.first("/api/collections/delete", { id: 9, changed: 1 });
    ctx.server.first("/api/albums/one", { id: 9, title: "x", description: "", header_style: "full", header_y: 50, slideshow: true, people_shown: true, download: true, cover: null, header: null, count: 0, live: false, mine: true, visibility: "family", published: false, shelves: [], cover_moved: false, header_moved: false, more_people: 0, collection: "x", saved: false, people: [], days: [] });
    ctx.server.first(/\/api\/albums(\?|$)/, { shelves: [{ id: 4, name: "Trips", albums: [] }], more: [], drafts: [] });
    ctx.item = ctx.document.getElementById("btn-publish-folder");
    await ctx.settle(100);
    return ctx;
  }
  const calls = (ctx, verb) => ctx.server.calls.filter((call) => call.url.includes(`/api/collections/${verb}`));

  test("a collection made for the folder that could not hold it is deleted, not left empty", async (t) => {
    const ctx = await publishView(t, ["Kite days"]);
    ctx.server.first("/api/collections/add", { error: "The folder could not be read." }, { status: 400 });
    ctx.item.click();
    await ctx.settle(200);
    assert.deepEqual(calls(ctx, "create").map((call) => call.body), [{ name: "Christmas" }]);
    assert.deepEqual(calls(ctx, "delete").map((call) => call.body), [{ id: 9 }], "the new collection is deleted again");
    assert.match(ctx.document.getElementById("status-text").textContent, /could not be read/);
  });

  test("a folder named like another year's takes its parent's name, then the next free number", async (t) => {
    const first = await publishView(t, ["Christmas", "Kite days"]);
    first.server.first("/api/collections/add", { added: 1 });
    first.item.click();
    await first.settle(200);
    assert.deepEqual(calls(first, "create").map((call) => call.body), [{ name: "Christmas (2024)" }]);
    assert.equal(calls(first, "delete").length, 0, "nothing deleted when the add worked");
    closeAllApps();
    const second = await publishView(t, ["Christmas", "Christmas (2024)"]);
    second.server.first("/api/collections/add", { added: 1 });
    second.item.click();
    await second.settle(200);
    assert.deepEqual(calls(second, "create").map((call) => call.body), [{ name: "Christmas (2024) 2" }]);
  });

  test("not offered in a browser that has not turned Albums on", async (t) => {
    const ctx = await publishView(t, ["Kite days"], false);
    assert.equal(ctx.item.classList.contains("hidden"), true);
  });
});
