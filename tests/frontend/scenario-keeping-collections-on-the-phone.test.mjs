/**
 * Owner scenario (V46): a person keeps collections on the phone (docs/plans/collections.md, cut 3;
 * web/tagpup/mobile-collections.js). The Collections tab lists their own in this library, each tile's picture counted
 * as the Grid's are; a tile opens the collection, a step of history: its folders (one gone marked, not opened) and its
 * photos, with Slideshow; Back with the slideshow open closes it alone, and Back again returns to the list; Show more
 * that fails says so with Try again, and one that then succeeds says what the collection said before; a folder opens live
 * in the Grid. A reply that lands after another tab,
 * or after Back, is not drawn. On a photo, Add to... lists the collections with New collection, Favorites first even
 * before the first heart made it, and adds the photo once however fast the taps, saying the server's count. The photo's heart (docs/plans/favorites.md, cut 3) is read for each
 * photo shown, hearts it once however fast the taps, draws the server's `hearted` and says it with Undo; Library's
 * Favorites opens the person's Favorites, or says how to make it. The owner deletes a collection open, asked first: Cancel
 * sends nothing, Delete sends it once however fast the taps and shows the list without it; one shared with them offers no
 * Delete.
 *
 * Every name is made up; the real library is photographs of real people, many of them minors.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, click, closeAllApps, testClock, answerDialogs, observed, LEAVE_OPEN, answer } from "./harness.mjs";
import { PHONE_PAGE, el, shown, settle, tab, pageState, phoneCard, phoneLayout } from "./phone-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const LIST = /\/api\/collections(\?|$)/;
const KEPT = [
  { id: 1, name: "Harbour summer", count: 3, cover: { id: 7, thumb: "/api/photo-thumb?id=7&v=1", media: "photo" } },
  { id: 2, name: "Kite days", count: 1, cover: null },
];
const OPENED = {
  1: { id: 1, name: "Harbour summer", ids: [7, 8], total: 2, held: [7], removable: [7], role: "owner", owner: "Ada Warden", members: 0, favorites: false, added_by: {}, folders: [
    { item: "@pictures/Regatta", folder: "D:\\Pictures\\Regatta", name: "Regatta", count: 1, missing: false, removable: true, added_by: null },
    { item: "@pictures/Old pier", folder: "D:\\Pictures\\Old pier", name: "Old pier", count: 0, missing: true, removable: true, added_by: null }] },
  2: { id: 2, name: "Kite days", ids: [9], total: 1, held: [9], removable: [9], role: "owner", owner: "Ada Warden", members: 0, favorites: false, added_by: {}, folders: [] },
};
const param = (url, name) => new URL(url, "http://localhost").searchParams.get(name);
const COAST = { kind: "tag", tag: "Trips/Coast", count: 2, score: 1, source: { kind: "keyword_only", value: "Trips/Coast" } };
/** A collection whose reply follows what is asked: its order, and the cloud item it is narrowed to. */
OPENED[4] = (url) => {
  const order = (ids) => (param(url, "order") === "taken-desc" ? [...ids].reverse() : ids);
  return { id: 4, name: "Cliff walks", ids: order([31, 32, 41]), total: 3, held: order([31, 32]), removable: [], role: "owner",
    owner: "Ada Warden", members: 0, favorites: false, added_by: {}, order: param(url, "order"),
    among: param(url, "among") ? order([31, 41]) : null, cloud: { total: 3, items: [COAST] },
    folders: [{ item: "@pictures/Headland", folder: "D:\\Pictures\\Headland", name: "Headland", count: 1, missing: false, removable: false, added_by: null }] };
};
const cardsOf = (url) => ({ cards: param(url, "ids").split(",").map(Number).map((id) => phoneCard(id, { title: `Photo ${id}` })) });

let KEPT_NOW = [];

async function phone(t) {
  KEPT_NOW = [...KEPT];
  const server = new FakeServer()
    .on("/api/databases", { databases: ["alpha", "beta"] })
    .on("/api/collections/photos", (url) => (typeof OPENED[param(url, "id")] === "function" ? OPENED[param(url, "id")](url) : OPENED[param(url, "id")]))
    .on("/api/collections/members", { members: [], family: [] })
    .on("/api/collections/add", () => ({ added: 0 }))   // not the 1 sent: the page says the server's count
    .on("/api/collections/create", (url, body) => ({ id: 3, name: body.name, changed: 1 }))
    .on("/api/collections/remove", { removed: 1 })
    .on("/api/collections/delete", (url, body) => { KEPT_NOW.splice(KEPT_NOW.findIndex((kept) => kept.id === body.id), 1); return { changed: 1 }; })
    .on(LIST, (url) => ({ shared: [], collections: url.includes("photos=")
      ? KEPT.map((kept) => ({ id: kept.id, name: kept.name, holding: kept.id === 1 ? 1 : 0 })) : [...KEPT_NOW] }))
    .on("/api/library/ids", () => ({ ids: [1, 2, 3], total: 3, of: 3, videos: [] }))
    .on("/api/library/cards", cardsOf)
    .on("/api/library/photo", (url) => ({ photo: { ...phoneCard(Number(param(url, "id"))), tags: [], title: "", caption: "" } }))
    .on("/api/tags", [])
    .on("/api/people", []);
  const ctx = await loadApp("phone", { t, server, url: PHONE_PAGE });
  ctx.dialogs = answerDialogs(ctx, () => null);
  return Object.assign(ctx, {
    press: async (element) => { click(ctx.window, element); await settle(ctx); },
    names: () => [...el(ctx, "collections-list").querySelectorAll(".collections-tile b")].map((b) => b.textContent),
    tile: (name) => [...el(ctx, "collections-list").querySelectorAll(".collections-tile")].find((b) => b.querySelector("b").textContent === name),
    photos: () => [...el(ctx, "collections-photos").querySelectorAll(".collections-photo")],
    lists: () => server.urls().filter((u) => LIST.test(u)),
  });
}

describe("Collections on the phone", () => {
  test("one open is newest first, oldest first once asked and kept, and its chips list only the photos holding a tag", async (t) => {
    const ctx = await phone(t);
    KEPT_NOW.push({ id: 4, name: "Cliff walks", count: 3, cover: null });
    await ctx.press(tab(ctx, "collections"));
    await ctx.press(ctx.tile("Cliff walks"));
    const opened = () => ctx.server.urls().filter((url) => url.includes("/api/collections/photos")).at(-1);
    const labels = () => ctx.photos().map((b) => b.getAttribute("aria-label"));
    const pill = (words) => [...el(ctx, "collections-order").querySelectorAll("button")].find((b) => b.textContent === words);
    assert.equal(param(opened(), "order"), "taken-desc", "newest first unless asked otherwise");
    assert.deepEqual([ctx.names(), labels()], [["Headland"], ["Photo 32", "Photo 31"]]);
    assert.deepEqual([...el(ctx, "collections-chips").querySelectorAll("button")].map((b) => b.textContent), ["Coast"]);
    await ctx.press(pill("Oldest first"));
    assert.equal(param(opened(), "order"), "taken");
    assert.deepEqual(labels(), ["Photo 31", "Photo 32"]);
    assert.equal(ctx.window.localStorage.getItem("tagpup.collections.order"), "taken", "kept, as the desktop keeps it");
    await ctx.press(el(ctx, "collections-chips").querySelector("button"));
    assert.deepEqual(JSON.parse(param(opened(), "among")), COAST.source);
    assert.deepEqual([ctx.names(), labels()], [[], ["Photo 31", "Photo 41"]], "only the photos holding it, the folder's too");
    assert.equal(el(ctx, "collections-all").textContent, "Only Coast (2) · Show all");
    await ctx.press(el(ctx, "collections-all"));
    assert.equal(param(opened(), "among"), null);
    assert.deepEqual([ctx.names(), labels()], [["Headland"], ["Photo 31", "Photo 32"]], "all of it again");
  });

  test("the tab lists the person's own and opens one to its folders and photos, with Slideshow; Back returns", async (t) => {
    const ctx = await phone(t);
    await ctx.press(tab(ctx, "collections"));
    assert.deepEqual(shown(ctx), ["collections"]);
    assert.equal(tab(ctx, "collections").getAttribute("aria-current"), "page");
    assert.deepEqual(ctx.names(), ["Harbour summer", "Kite days"]);
    assert.match(ctx.tile("Harbour summer").textContent, /3 photos/);
    assert.ok(ctx.lists().every((u) => u.startsWith("/alpha/")), "another library's collections asked: " + ctx.lists());
    assert.ok(observed(ctx.window).includes(ctx.tile("Harbour summer")), "the cover's tile is not counted as the Grid's are");

    await ctx.press(ctx.tile("Harbour summer"));
    assert.equal(el(ctx, "collections-heading").textContent, "Harbour summer");
    assert.deepEqual(ctx.names(), ["Regatta", "Old pier"]);
    assert.ok(ctx.tile("Old pier").disabled, "a folder gone opens");
    assert.match(ctx.tile("Old pier").textContent, /Missing/);
    assert.equal(ctx.photos().length, 1, "Photo 8, there through the folder Regatta, was listed flat beside the folder");
    assert.ok(ctx.photos().every((photo) => observed(ctx.window).includes(photo)), "the photos are not counted");

    await ctx.press(ctx.photos()[0]);
    const show = ctx.document.querySelector(".slideshow");
    assert.ok(show && show.classList.contains("active"), "a photo did not open the slideshow");
    assert.match(show.querySelector(".slideshow-said").textContent, /Harbour summer · 1 of 2/,
      "the slideshow shows all of it, the folder's photo too");

    await ctx.press(el(ctx, "bar-back"));
    assert.ok(!show.classList.contains("active"), "Back left the slideshow open");
    assert.equal(el(ctx, "collections-heading").textContent, "Harbour summer", "Back with the slideshow open left the collection");
    await ctx.press(el(ctx, "bar-back"));
    assert.equal(el(ctx, "collections-heading").textContent, "Collections");
    assert.deepEqual(ctx.names(), ["Harbour summer", "Kite days"]);
    assert.equal(ctx.photos().length, 0);
  });

  test("Show more that fails says so with Try again; Show more again that succeeds says what the collection said before", async (t) => {
    const ctx = await phone(t);
    const ids = Array.from({ length: 70 }, (_, i) => 100 + i);
    ctx.server.first("/api/collections/photos", () => ({ id: 1, name: "Harbour summer", ids, total: 70, held: ids, removable: [], role: "look",
      owner: "Wren Ashby", members: 1, favorites: false, added_by: {}, folders: [] }));
    let failing = false;
    ctx.server.first("/api/library/cards", (url) => (failing ? answer(503, { error: "The library is busy." }) : cardsOf(url)));
    await ctx.press(tab(ctx, "collections"));
    await ctx.press(ctx.tile("Harbour summer"));
    const whose = "Wren Ashby's collection: you can look at it.";
    assert.equal(el(ctx, "collections-said").textContent, whose);
    assert.equal(ctx.photos().length, 60);

    failing = true;
    await ctx.press(el(ctx, "collections-more"));
    assert.match(el(ctx, "collections-said").textContent, /busy/);
    assert.ok(!el(ctx, "collections-retry").classList.contains("hidden"), "Try again not offered");
    assert.ok(!el(ctx, "collections-more").classList.contains("hidden"), "Show more not offered again");

    failing = false;
    await ctx.press(el(ctx, "collections-more"));
    assert.equal(ctx.photos().length, 70);
    assert.equal(el(ctx, "collections-said").textContent, whose, "the failure still said after Show more succeeded");
    assert.ok(!el(ctx, "collections-said").classList.contains("problem"), "said as a problem after Show more succeeded");
    assert.ok(el(ctx, "collections-retry").classList.contains("hidden"), "Try again still offered after Show more succeeded");
  });

  test("Edit puts a Remove on what the person put there; a Remove takes it out and keeps Edit on; Share opens the sheet", async (t) => {
    const ctx = await phone(t);
    await ctx.press(tab(ctx, "collections"));
    await ctx.press(ctx.tile("Harbour summer"));
    const removes = () => [...ctx.document.querySelectorAll(".collections-remove")];
    const screen = ctx.document.querySelector(".collections-screen");
    assert.ok(!screen.classList.contains("editing"), "Edit on before it was pressed");
    assert.equal(removes().length, 3, "a Remove on each folder and each photo held of its own");
    await ctx.press(el(ctx, "collections-edit"));
    assert.ok(screen.classList.contains("editing"));
    assert.equal(el(ctx, "collections-edit").textContent, "Done");
    const photo7 = ctx.photos()[0].parentElement.querySelector(".collections-remove");
    assert.ok(photo7, "Photo 7, held of its own, offers no Remove");
    await ctx.press(photo7);
    assert.deepEqual(ctx.server.lastBody("/api/collections/remove"), { id: 1, photos: [7] });
    assert.ok(screen.classList.contains("editing"), "a Remove turned Edit off");
    await ctx.press(ctx.tile("Old pier").parentElement.querySelector(".collections-remove"));
    assert.deepEqual(ctx.server.lastBody("/api/collections/remove"), { id: 1, item: "@pictures/Old pier" });
    ctx.dialogs.answer = LEAVE_OPEN;
    await ctx.press(el(ctx, "collections-share"));
    assert.ok(ctx.document.querySelector(".share-sheet") || ctx.dialogs.asked.some((q) => q.title === "Share publicly"),
      "Share opened neither the sheet nor what to ask");
    await ctx.press(el(ctx, "bar-back"));
    await ctx.press(ctx.tile("Kite days"));
    assert.ok(!screen.classList.contains("editing"), "Edit stayed on into another collection");
  });

  test("the owner deletes a collection open, asked first, once however fast the taps; the list shows without it", async (t) => {
    const ctx = await phone(t);
    await ctx.press(tab(ctx, "collections"));
    await ctx.press(ctx.tile("Harbour summer"));
    const remove = el(ctx, "collections-delete");
    assert.ok(!remove.classList.contains("hidden"), "the owner is not offered Delete");

    ctx.dialogs.answer = false;
    await ctx.press(remove);
    assert.equal(ctx.dialogs.asked.at(-1).title, "Delete collection");
    assert.match(ctx.dialogs.asked.at(-1).text, /photos in it stay where they are/);
    assert.equal(ctx.server.urls().filter((u) => u.includes("/api/collections/delete")).length, 0, "Cancel deleted it");
    assert.equal(el(ctx, "collections-heading").textContent, "Harbour summer");

    ctx.dialogs.answer = true;
    click(ctx.window, remove);
    click(ctx.window, remove);
    await settle(ctx);
    assert.equal(ctx.server.urls().filter((u) => u.includes("/api/collections/delete")).length, 1, "rapid taps deleted twice");
    assert.deepEqual(ctx.server.lastBody("/api/collections/delete"), { id: 1 });
    assert.equal(el(ctx, "collections-heading").textContent, "Collections");
    assert.deepEqual(ctx.names(), ["Kite days"]);
    assert.ok(remove.classList.contains("hidden"), "Delete still offered over the list");
  });

  test("a collection shared with the person offers no Delete", async (t) => {
    const ctx = await phone(t);
    ctx.server.first("/api/collections/photos", () => ({ ...OPENED[2], role: "add", owner: "Wren Ashby" }));
    await ctx.press(tab(ctx, "collections"));
    await ctx.press(ctx.tile("Kite days"));
    assert.ok(el(ctx, "collections-delete").classList.contains("hidden"), "a member is offered Delete");
  });

  test("a folder of a collection opens live in the Grid, with its subfolders", async (t) => {
    const ctx = await phone(t);
    phoneLayout(ctx);
    await ctx.press(tab(ctx, "collections"));
    await ctx.press(ctx.tile("Harbour summer"));
    await ctx.press(ctx.tile("Regatta"));
    assert.deepEqual(shown(ctx), ["grid"]);
    const view = pageState(ctx).view;
    assert.deepEqual([view.kind, view.value, view.recursive], ["folder", "D:\\Pictures\\Regatta", true]);
  });

  test("a reply that lands after another tab, or after Back, is not drawn", async (t) => {
    const ctx = await phone(t);
    let release = null;
    // The first list read is slow; every later one answers at once.
    ctx.server.first(LIST, () => (release ? { shared: [], collections: KEPT }
      : new Promise((resolve) => { release = () => resolve({ shared: [], collections: [KEPT[1]] }); })));
    await ctx.press(tab(ctx, "collections"));
    await ctx.press(tab(ctx, "today"));
    release();
    await settle(ctx);
    assert.deepEqual(shown(ctx), ["today"]);
    assert.deepEqual(ctx.names(), [], "the list was drawn under Today");

    await ctx.press(tab(ctx, "collections"));
    assert.deepEqual(ctx.names(), ["Harbour summer", "Kite days"], "shown again, it asks again");

    let opened = null;
    ctx.server.first("/api/collections/photos", () => (opened ? OPENED[2]
      : new Promise((resolve) => { opened = () => resolve(OPENED[2]); })));
    await ctx.press(ctx.tile("Kite days"));
    await ctx.press(el(ctx, "bar-back"));
    opened();
    await settle(ctx);
    assert.equal(el(ctx, "collections-heading").textContent, "Collections");
    assert.deepEqual(ctx.names(), ["Harbour summer", "Kite days"], "the collection left was drawn over the list");
    assert.equal(ctx.photos().length, 0);
  });
});

describe("The phone's add sheet", () => {
  /** Library's All photos, and the photo `id` opened from it. */
  async function onPhoto(t, answer) {
    const ctx = await phone(t);
    ctx.dialogs.answer = answer;
    phoneLayout(ctx);
    await ctx.press(tab(ctx, "browse"));
    await ctx.press(el(ctx, "browse-all"));
    await settle(ctx, 100);
    await ctx.press([...el(ctx, "grid-cards").querySelectorAll(".phone-card[data-id]")].find((c) => c.dataset.id === "2"));
    assert.deepEqual(shown(ctx), ["photo"]);
    ctx.adds = () => ctx.server.calls.filter((call) => call.url.includes("/api/collections/add")).map((call) => call.body);
    ctx.removes = () => ctx.server.calls.filter((call) => call.url.includes("/api/collections/remove")).map((call) => call.body);
    ctx.toasts = () => [...el(ctx, "edit-toasts").children].map((toast) => toast.textContent);
    return ctx;
  }

  const CHOICES = [["new", "New collection"], ["cancel", "Cancel"], ["save", "Save"]];
  /** Favorites, offered first while the person has none (the heart's first press makes it). */
  const NO_FAVORITES_YET = ["favorites", "Favorites", false, false];

  test("rapid taps on Add to... ask once: its collections ticked as they hold the photo, a tick adds it and an untick takes it out", async (t) => {
    const ctx = await onPhoto(t, (question) => {
      if (question.title !== "Collections") return null;
      question.tick("2");
      question.tick("1");
      return "save";
    });
    ctx.server.first("/api/collections/add", { added: 1 });
    for (let n = 0; n < 4; n++) click(ctx.window, el(ctx, "photo-collect"));
    await settle(ctx);
    const asked = ctx.dialogs.asked.filter((q) => q.title === "Collections");
    assert.equal(asked.length, 1);
    assert.deepEqual(asked[0].checks, [NO_FAVORITES_YET, ["1", "Harbour summer", true, false], ["2", "Kite days", false, false]]);
    assert.deepEqual(asked[0].choices, CHOICES);
    assert.deepEqual(ctx.lists().filter((u) => u.includes("photos=")), ["/alpha/api/collections?photos=2"]);
    assert.deepEqual(ctx.adds(), [{ id: 2, photos: [2] }]);
    assert.deepEqual(ctx.removes(), [{ id: 1, photos: [2] }]);
    assert.deepEqual(ctx.toasts(), ["Removed from Harbour summer. Added to Kite days."]);
  });

  test("one holding the photo through a folder is ticked and held; Save with nothing changed writes nothing", async (t) => {
    const ctx = await onPhoto(t, (question) => (question.title === "Collections" ? "save" : null));
    ctx.server.first(LIST, { shared: [{ id: 5, name: "Pier", owner: "Tern", holding: 1, in_folders: 0 }], collections: [
      { id: 1, name: "Harbour summer", holding: 1, in_folders: 1 }, { id: 2, name: "Kite days", holding: 0, in_folders: 0 }] });
    await ctx.press(el(ctx, "photo-collect"));
    assert.deepEqual(ctx.dialogs.asked.at(-1).checks, [NO_FAVORITES_YET, ["1", "Harbour summer", true, true], ["2", "Kite days", false, false],
      ["5", "Pier (Tern's)", true, false]]);
    assert.deepEqual([ctx.adds(), ctx.removes()], [[], []]);
    assert.deepEqual(ctx.toasts(), ["Nothing changed."]);
  });

  test("an untick of a shared collection whose photo someone else added says it stays", async (t) => {
    const ctx = await onPhoto(t, (question) => {
      if (question.title !== "Collections") return null;
      question.tick("5");
      return "save";
    });
    ctx.server.first(LIST, { shared: [{ id: 5, name: "Pier", owner: "Tern", holding: 1, in_folders: 0 }], collections: [] });
    ctx.server.first("/api/collections/remove", { removed: 0 });
    await ctx.press(el(ctx, "photo-collect"));
    assert.deepEqual(ctx.removes(), [{ id: 5, photos: [2] }]);
    assert.deepEqual(ctx.toasts(), ["Not removed from Pier (Tern's): only the person who added it there can."]);
  });

  test("a write refused part way says what was done and the server's sentence", async (t) => {
    const ctx = await onPhoto(t, (question) => {
      if (question.title !== "Collections") return null;
      question.tick("1");
      question.tick("2");
      return "save";
    });
    ctx.server.first("/api/collections/add", () => answer(400, { error: "Kite days is full." }));
    await ctx.press(el(ctx, "photo-collect"));
    assert.deepEqual(ctx.toasts(), ["Removed from Harbour summer. Kite days is full."]);
  });

  test("New collection makes one, ticked, and Save adds the photo to it; Cancel writes nothing", async (t) => {
    const ctx = await onPhoto(t, (question) => {
      if (question.kind === "name") return "Lantern walk";
      return question.checks.length === 3 ? "new" : "save";
    });
    ctx.server.first("/api/collections/add", { added: 1 });
    await ctx.press(el(ctx, "photo-collect"));
    assert.deepEqual(ctx.server.lastBody("/api/collections/create"), { name: "Lantern walk" });
    assert.deepEqual(ctx.dialogs.asked.at(-1).checks.at(-1), ["3", "Lantern walk", true, false]);
    assert.deepEqual(ctx.adds(), [{ id: 3, photos: [2] }]);
    assert.deepEqual(ctx.toasts(), ["Added to Lantern walk."]);

    ctx.dialogs.answer = (question) => { question.tick("2"); return null; };
    await ctx.press(el(ctx, "photo-collect"));
    assert.equal(ctx.adds().length, 1, "Cancel added");
  });

  test("Favorites unticked is its heart's write, and reads the photo's heart again", async (t) => {
    const ctx = await onPhoto(t, (question) => {
      if (question.title !== "Collections") return null;
      question.tick("9");
      return "save";
    });
    ctx.server.first(LIST, { shared: [], collections: [{ id: 9, name: "Favorites", holding: 1, in_folders: 0, favorites: true }] });
    ctx.server.first("/api/collections/favorite", { changed: 1, hearted: [] });
    const reads = () => ctx.server.urls().filter((u) => u.includes("/api/collections/favorites")).length;
    const before = reads();
    await ctx.press(el(ctx, "photo-collect"));
    assert.deepEqual(ctx.server.calls.filter((call) => call.method === "POST" && call.url.includes("/api/collections/favorite"))
      .map((call) => call.body), [{ ids: [2], on: false }]);
    assert.deepEqual(ctx.removes(), []);
    assert.deepEqual(ctx.toasts(), ["Removed from Favorites."]);
    assert.equal(reads(), before + 1, "the heart kept showing it hearted");
  });

  test("the phone's Back with Add to... open closes the question and stays on the photo", async (t) => {
    const ctx = await onPhoto(t, LEAVE_OPEN);
    await ctx.press(el(ctx, "photo-collect"));
    assert.equal(ctx.document.querySelectorAll(".page-question").length, 1);
    ctx.window.history.back();
    await settle(ctx, 100);
    assert.equal(ctx.document.querySelectorAll(".page-question").length, 0, "Back left the question open over the Grid");
    assert.deepEqual(shown(ctx), ["photo"], "Back closed the question and the photo too");
    assert.deepEqual(ctx.adds(), []);
    await ctx.press(el(ctx, "bar-back"));
    assert.deepEqual(shown(ctx), ["grid"], "the next Back leaves the photo");
  });
});

describe("The phone's heart", () => {
  /** The photo 2 opened from Library's All photos, with Favorites holding `hearted`; a write held when `hold`. */
  async function hearting(t, { hearted = [], hold = false } = {}) {
    const ctx = await phone(t);
    const kept = new Set(hearted);
    ctx.releases = [];
    ctx.server.first("/api/collections/favorite", (url, body) => {
      const changed = body.ids.filter((id) => kept.has(id) !== body.on).length;
      body.ids.forEach((id) => (body.on ? kept.add(id) : kept.delete(id)));
      const reply = { changed, hearted: body.ids.filter((id) => kept.has(id)) };
      return hold ? new Promise((resolve) => ctx.releases.push(() => resolve(reply))) : reply;
    });
    ctx.server.first(/\/api\/collections\/favorites\?/, (url) => ({ hearted: param(url, "ids").split(",").map(Number).filter((id) => kept.has(id)) }));
    phoneLayout(ctx);
    await ctx.press(tab(ctx, "browse"));
    await ctx.press(el(ctx, "browse-all"));
    await settle(ctx, 100);
    await ctx.press([...el(ctx, "grid-cards").querySelectorAll(".phone-card[data-id]")].find((c) => c.dataset.id === "2"));
    assert.deepEqual(shown(ctx), ["photo"]);
    ctx.writes = () => ctx.server.calls.filter((call) => call.url.includes("/api/collections/favorite") && call.method === "POST").map((call) => call.body);
    ctx.toasts = () => [...el(ctx, "edit-toasts").children].map((toast) => toast.querySelector("span").textContent);
    ctx.pressed = () => el(ctx, "photo-heart").getAttribute("aria-pressed");
    return ctx;
  }

  test("a hearted photo shows its heart; a tap takes it out, says so, and Undo puts it back", async (t) => {
    const ctx = await hearting(t, { hearted: [2] });
    assert.equal(ctx.pressed(), "true");
    await ctx.press(el(ctx, "photo-heart"));
    assert.deepEqual(ctx.writes(), [{ ids: [2], on: false }]);
    assert.equal(ctx.pressed(), "false");
    assert.deepEqual(ctx.toasts(), ["Removed from Favorites."]);
    await ctx.press(el(ctx, "edit-toasts").querySelector(".edit-undo"));
    assert.deepEqual(ctx.writes().at(-1), { ids: [2], on: true });
    assert.equal(ctx.pressed(), "true");
    assert.equal(el(ctx, "edit-toasts").lastChild.querySelector(".edit-undo"), null, "an Undo of the Undo");
  });

  test("rapid taps on the heart send one write, the server's answer drawn", async (t) => {
    const ctx = await hearting(t, { hold: true });
    assert.equal(ctx.pressed(), "false");
    for (let n = 0; n < 4; n++) click(ctx.window, el(ctx, "photo-heart"));
    await settle(ctx);
    assert.equal(ctx.writes().length, 1);
    ctx.releases.forEach((release) => release());
    await settle(ctx);
    assert.equal(ctx.pressed(), "true");
    assert.deepEqual(ctx.toasts(), ["Added to Favorites."]);
  });

  test("a heart's read answered after the heart was pressed draws nothing over the press", async (t) => {
    const ctx = await hearting(t);
    await ctx.press(el(ctx, "bar-back"));
    let release = null;
    ctx.server.first(/\/api\/collections\/favorites\?/, () => new Promise((resolve) => { release = () => resolve({ hearted: [] }); }));
    await ctx.press([...el(ctx, "grid-cards").querySelectorAll(".phone-card[data-id]")].find((c) => c.dataset.id === "2"));
    assert.ok(release, "the photo's heart is being read");
    await ctx.press(el(ctx, "photo-heart"));
    assert.equal(ctx.pressed(), "true");
    release();
    await settle(ctx);
    assert.equal(ctx.pressed(), "true", "the older read drew over the press");
  });

  test("Library's Favorites opens the person's Favorites, or says how to make one", async (t) => {
    const ctx = await hearting(t);
    await ctx.press(el(ctx, "bar-back"));
    await ctx.press(tab(ctx, "browse"));
    await ctx.press(el(ctx, "browse-favorites"));
    assert.deepEqual(ctx.toasts(), ["No favorites yet: tap the heart on a photo to add it."]);
    ctx.server.first(LIST, () => ({ shared: [], collections: [{ id: 2, name: "Favorites", holding: 0, favorites: true }] }));
    await ctx.press(el(ctx, "browse-favorites"));
    assert.deepEqual(shown(ctx), ["collections"]);
    assert.equal(el(ctx, "collections-heading").textContent, "Kite days", "the collection the light read marked");
  });
});
