/**
 * Owner scenario (V45): a person hearts photos into their own Favorites on the desktop (docs/plans/favorites.md, cut 2;
 * web/tagpup/favorite.js). The cards a draw built are asked once which are hearted, and a hearted card shows its heart;
 * a card's heart hearts it, the server's `hearted` drawn and its count said; rapid clicks on one heart send one write; F
 * hearts the open photo and its head's heart follows; the panel's Favorite and Unfavorite send the selection at once and
 * say the server's count; deleting Favorites on the Collections page says everything in it is no longer a favorite.
 * Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { answerDialogs, click, closeAllApps, testClock } from "./harness.mjs";
import { loadViewPage, pageErrors } from "./view-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const FAVORITES = /\/api\/collections\/favorites\?/;

describe("Favorites, the desktop's heart", () => {
  afterEach(() => assert.deepEqual(pageErrors(), [], "the page raised an error"));

  async function view(t, { hearted = [13], hold = false, throughFolder = [] } = {}) {
    const ctx = await loadViewPage(t, { search: "?view=all" });
    const kept = new Set(hearted);
    ctx.releases = [];
    ctx.server.first("/api/collections/favorite", (url, body) => {
      const before = body.ids.filter((id) => kept.has(id) !== body.on).length;
      body.ids.forEach((id) => (body.on ? kept.add(id) : !throughFolder.includes(id) && kept.delete(id)));
      const reply = { changed: before, hearted: body.ids.filter((id) => kept.has(id)) };
      return hold ? new Promise((resolve) => ctx.releases.push(() => resolve(reply))) : reply;
    });
    // After the write's, so that it is tried first: "/api/collections/favorite" is in the read's address too.
    ctx.server.first(FAVORITES, (url) => ({ hearted: decodeURIComponent(url.split("ids=")[1]).split(",").map(Number).filter((id) => kept.has(id)) }));
    ctx.writes = () => ctx.server.calls.filter((call) => call.url.includes("/api/collections/favorite") && call.method === "POST").map((call) => call.body);
    ctx.heartOf = (id) => ctx.cardById(id).querySelector(".thumbnail-heart");
    ctx.status = () => ctx.document.getElementById("status-text").textContent;
    // The grid was drawn before the test's answer: the hearts are read again as the server answers now.
    ctx.module("favorite.js").forgetHearts();
    await ctx.settle(60);
    return ctx;
  }

  test("asks once which drawn cards are hearted, and a hearted card shows its heart", async (t) => {
    const ctx = await view(t);
    const asks = ctx.server.urls().filter((u) => FAVORITES.test(u));
    assert.ok(asks.length >= 1, "the hearts were never asked");
    assert.ok(asks.at(-1).includes("13"), asks.at(-1));
    assert.ok(ctx.heartOf(13).classList.contains("hearted"));
    assert.equal(ctx.heartOf(13).getAttribute("aria-pressed"), "true");
    assert.ok(!ctx.heartOf(12).classList.contains("hearted"));
    const before = asks.length;
    ctx.state.grid.refresh();
    await ctx.settle(60);
    assert.equal(ctx.server.urls().filter((u) => FAVORITES.test(u)).length, before, "a redraw asked again what it knows");
  });

  test("a card's heart hearts it without selecting it, and says the server's count", async (t) => {
    const ctx = await view(t);
    click(ctx.window, ctx.heartOf(12));
    await ctx.settle(60);
    assert.deepEqual(ctx.writes(), [{ ids: [12], on: true }]);
    assert.ok(ctx.heartOf(12).classList.contains("hearted"));
    assert.equal(ctx.status(), "Added to Favorites.");
    assert.deepEqual(ctx.selectedIds(), [], "the heart's click selected the card");
    click(ctx.window, ctx.heartOf(13));
    await ctx.settle(60);
    assert.deepEqual(ctx.writes().at(-1), { ids: [13], on: false });
    assert.ok(!ctx.heartOf(13).classList.contains("hearted"));
    assert.equal(ctx.status(), "Removed from Favorites.");
  });

  test("a photo Favorites holds through a folder stays hearted when unhearted, and says why", async (t) => {
    const ctx = await view(t, { throughFolder: [13] });
    click(ctx.window, ctx.heartOf(13));
    await ctx.settle(60);
    assert.deepEqual(ctx.writes(), [{ ids: [13], on: false }]);
    assert.ok(ctx.heartOf(13).classList.contains("hearted"), "the server's answer drawn, not the click's guess");
    assert.equal(ctx.status(), "Still in Favorites: a folder in Favorites holds it.", "it said 'Not in Favorites.' beside a filled heart");
  });

  test("an Add to... reads the hearts again; Favorite for a selection with a heart's write out says so", async (t) => {
    const ctx = await view(t, { hold: true });
    ctx.server.first("/api/collections/add", { added: 2 });
    const reads = () => ctx.server.urls().filter((u) => FAVORITES.test(u)).length;
    const before = reads();
    ctx.dialogs.answer = (question) => (question.title === "Add to a collection" ? "1" : true);
    ctx.server.first(/\/api\/collections(\?|$)/, { shared: [], collections: [{ id: 1, name: "Favorites", holding: 0, favorites: true }] });
    for (const id of [12, 14]) click(ctx.window, ctx.cardById(id).querySelector(".thumbnail-checkbox"));
    await ctx.settle(400);
    ctx.document.getElementById("btn-collections-add").click();
    await ctx.settle(400);
    assert.ok(reads() > before, "photos added to Favorites through Add to... kept empty hearts until a reload");
    click(ctx.window, ctx.heartOf(12));
    await ctx.settle(60);
    ctx.document.getElementById("btn-favorite-selection").click();
    await ctx.settle(400);
    assert.equal(ctx.writes().length, 1, "the card's heart alone");
    assert.equal(ctx.document.getElementById("selection-collections-said").textContent,
      "A heart of one of these is still being saved: try again in a moment.", "it did nothing and said nothing");
  });

  test("rapid clicks on one heart send one write", async (t) => {
    const ctx = await view(t, { hold: true });
    for (let n = 0; n < 4; n++) click(ctx.window, ctx.heartOf(12));
    await ctx.settle(60);
    assert.equal(ctx.writes().length, 1);
    ctx.releases.forEach((release) => release());
    await ctx.settle(60);
    assert.ok(ctx.heartOf(12).classList.contains("hearted"));
  });

  test("F hearts the open photo, and its head's heart follows", async (t) => {
    const ctx = await view(t);
    await ctx.module("photo.js").openLibraryPhoto(12);
    await ctx.settle(60);
    const button = ctx.document.getElementById("btn-photo-heart");
    assert.equal(button.hidden, false);
    assert.equal(button.getAttribute("aria-pressed"), "false");
    ctx.document.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "f", bubbles: true }));
    await ctx.settle(60);
    assert.deepEqual(ctx.writes(), [{ ids: [12], on: true }]);
    assert.equal(button.getAttribute("aria-pressed"), "true");
    click(ctx.window, button);
    await ctx.settle(60);
    assert.deepEqual(ctx.writes().at(-1), { ids: [12], on: false });
    assert.equal(button.getAttribute("aria-pressed"), "false");
  });

  test("beside the open photo's heart: Add to collection, a checklist once however fast the clicks, and the photo's own menu", async (t) => {
    const ctx = await view(t);
    ctx.server.first(/\/api\/collections\?photos=/, { collections: [{ id: 4, name: "Holiday card", holding: 0, in_folders: 0 },
      { id: 5, name: "Lake", holding: 1, in_folders: 0 }], shared: [] });
    ctx.server.first("/api/collections/add", { added: 1 });
    ctx.server.first("/api/collections/remove", { removed: 1 });
    const asked = answerDialogs(ctx, (question) => {
      question.tick("4");
      question.tick("5");
      return "save";
    });
    await ctx.module("photo.js").openLibraryPhoto(12);
    await ctx.settle(60);
    const add = ctx.document.getElementById("btn-photo-collect");
    assert.equal(add.hidden, false, "a photo of the library offers Add to collection");
    click(ctx.window, add);
    click(ctx.window, add);
    await ctx.settle(60);
    assert.equal(asked.asked.length, 1, "two clicks asked twice");
    assert.deepEqual(asked.asked[0].checks, [["4", "Holiday card", false, false], ["5", "Lake", true, false]]);
    assert.deepEqual(ctx.server.calls.filter((call) => /\/api\/collections\/(add|remove)/.test(call.url)).map((call) => call.body),
      [{ id: 4, photos: [12] }, { id: 5, photos: [12] }]);
    assert.equal(ctx.status(), "Added to Holiday card. Removed from Lake.");
    const menu = ctx.document.querySelector("#photo-menu-slot .photo-menu-button");
    assert.ok(menu, "the open photo has no menu of its own");
    click(ctx.window, menu);
    await ctx.settle(10);
    const download = ctx.document.querySelector("#photo-menu-slot .photo-menu-item");
    assert.equal(download.textContent, "Download original");
    assert.match(download.getAttribute("href"), /\/api\/photo-file\?id=12&v=/);
    asked.stop();
  });

  test("the panel's Favorite and Unfavorite send the selection at once and say the server's count", async (t) => {
    const ctx = await view(t);
    for (const id of [12, 13, 14]) click(ctx.window, ctx.cardById(id).querySelector(".thumbnail-checkbox"));
    await ctx.settle(400);
    ctx.document.getElementById("btn-favorite-selection").click();
    await ctx.settle(400);
    assert.deepEqual(ctx.writes(), [{ ids: [12, 13, 14], on: true }]);
    assert.equal(ctx.document.getElementById("selection-collections-said").textContent, "Added 2 to Favorites.",
      "the server's count, not the 3 sent");
    assert.ok([12, 13, 14].every((id) => ctx.heartOf(id).classList.contains("hearted")));
    ctx.document.getElementById("btn-unfavorite-selection").click();
    await ctx.settle(400);
    assert.deepEqual(ctx.writes().at(-1), { ids: [12, 13, 14], on: false });
    assert.equal(ctx.document.getElementById("selection-collections-said").textContent, "Removed 3 from Favorites.");
  });
});
