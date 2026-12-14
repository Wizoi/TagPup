/**
 * Owner scenario (V51): the family look at the albums on the phone (docs/plans/albums.md, cut 4;
 * web/tagpup/mobile-albums.js). Albums is the first tab of the bar; its screen is the band named for the library, the
 * newest album large, the person's own drafts and the shelves of covers, each cover counted as the Grid's are; the
 * person's picture at its top opens My account (scenario-a-role-sees-only-what-it-may-do). A tile opens the album, one
 * step and one read however fast the taps: its header in its style, its feature buttons in a row, its people and its
 * photos by day in three columns, a photo opening the slideshow at it, Download the server's ZIP of this library. A
 * viewer is sent no drafts and sees none, nor the owner's marks; a reply landing after another tab is not drawn; another
 * library is another page, asking that library's albums.
 *
 * Every name is made up; the real library is photographs of real people, many of them minors.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, click, closeAllApps, testClock, observed } from "./harness.mjs";
import { PHONE_PAGE, el, shown, settle, tab, phoneCard } from "./phone-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const LIST = /\/api\/albums(\?|$)/;
const cover = (id) => ({ id, thumb: `/api/photo-thumb?id=${id}&v=1`, media: "photo" });
const album = (id, title, extra = {}) => ({ id, title, count: 2, first: "2025-06-12", last: "2025-06-20",
  published_at: `2026-0${id}-01T10:00:00+00:00`, cover: cover(id * 10), live: false, mine: false, published: true, visibility: "family", ...extra });
const OWNERS = {
  shelves: [{ id: 1, name: "Trips", albums: [album(1, "Harbor summer", { published_at: "2026-09-01T10:00:00+00:00", mine: true, visibility: "unlisted", live: true }), album(2, "Pier days")] },
    { id: 2, name: "Holidays", albums: [] }],
  more: [album(3, "Kite days", { cover: null })],
  drafts: [album(4, "Lantern walk", { mine: true, published: false, published_at: null })],
};
/** What a viewer is sent: the server keeps the owner's drafts and marks to the owner (services/albums.listed). */
const VIEWERS = { ...OWNERS, shelves: [{ ...OWNERS.shelves[0], albums: [album(1, "Harbor summer", { published_at: "2026-09-01T10:00:00+00:00" }), album(2, "Pier days")] }, OWNERS.shelves[1]], drafts: [] };
const OPENED = {
  id: 1, title: "Harbor summer", description: "Nine days at the cabin.", header_style: "fade", header_y: 30, slideshow: true,
  people_shown: true, download: true, cover: 10, header: 11, count: 3, live: true, mine: false, visibility: "family", published: true,
  shelves: [1], more_people: 0,
  days: [{ day: "2025-06-12", ids: [10, 11] }, { day: "2025-06-14", ids: [12] }],
  people: [{ name: "Tern Holloway", count: 2, person: "People/Tern Holloway", person_id: 5 }],
};
const param = (url, name) => new URL(url, "http://localhost").searchParams.get(name);

async function phone(t, { url = PHONE_PAGE, listed = OWNERS } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["alpha", "beta"] })
    .on("/api/albums/one", () => OPENED)
    .on(LIST, listed)
    .on("/api/library/cards", (asked) => ({ cards: param(asked, "ids").split(",").map(Number).map((id) => phoneCard(id, { title: `Photo ${id}` })) }));
  const ctx = await loadApp("phone", { t, server, url });
  return Object.assign(ctx, {
    press: async (element) => { click(ctx.window, element); await settle(ctx); },
    home: () => el(ctx, "albums-home"),
    titles: () => [...el(ctx, "albums-home").querySelectorAll(".phone-album-tile b")].map((b) => b.textContent),
    tile: (title) => [...el(ctx, "albums-home").querySelectorAll(".phone-album-tile")].find((b) => b.querySelector("b").textContent === title),
    shelves: () => [...el(ctx, "albums-home").querySelectorAll(".phone-album-shelf > h2")].map((h) => h.firstChild.textContent),
    asked: (pattern) => server.urls().filter((u) => pattern.test(u)),
  });
}

describe("Albums on the phone", () => {
  test("the first tab: the band named for the library, the newest album large, the owner's drafts, then the shelves holding an album", async (t) => {
    const ctx = await phone(t);
    assert.equal(ctx.document.querySelector("#tabs [data-tab]").dataset.tab, "albums", "Albums is the bar's first tab");
    await ctx.press(tab(ctx, "albums"));
    assert.deepEqual(shown(ctx), ["albums"]);
    assert.equal(tab(ctx, "albums").getAttribute("aria-current"), "page");
    assert.equal(ctx.home().querySelector(".albums-band h1").textContent, "alpha");
    assert.equal(ctx.home().querySelector(".albums-band p").textContent, "3 albums on 2 shelves · 1 draft");
    assert.equal(ctx.home().querySelector(".phone-album-feature b").textContent, "Harbor summer", "the one published last");
    assert.deepEqual(ctx.shelves(), ["Drafts", "Trips", "More albums"], "a shelf with no album is not shown on the phone");
    assert.match(ctx.home().querySelector(".phone-album-feature").textContent, /Anyone with the link · Live/, "the owner's marks on their own");
    assert.ok(observed(ctx.window).includes(ctx.tile("Pier days")), "a cover is not counted as the Grid's are");
    assert.ok(ctx.asked(LIST).every((u) => u.startsWith("/alpha/")), "another library's albums asked: " + ctx.asked(LIST));
  });

  test("a viewer is sent no drafts and sees none, nor any owner's mark", async (t) => {
    const ctx = await phone(t, { listed: VIEWERS });
    await ctx.press(tab(ctx, "albums"));
    assert.deepEqual(ctx.shelves(), ["Trips", "More albums"]);
    assert.ok(!ctx.titles().includes("Lantern walk"));
    assert.equal(ctx.home().querySelector(".albums-band p").textContent, "3 albums on 2 shelves");
    assert.equal(ctx.home().querySelectorAll(".phone-album-marks").length, 0);
  });

  test("rapid taps on a tile open one album, one step and one read: its header, buttons, people and photos by day; Back is the shelves", async (t) => {
    const ctx = await phone(t);
    await ctx.press(tab(ctx, "albums"));
    const steps = ctx.window.history.length;
    const tile = ctx.tile("Pier days");
    click(ctx.window, tile);
    click(ctx.window, tile);
    await ctx.press(tile);
    assert.equal(ctx.window.history.length, steps + 1, "three taps, one step");
    assert.equal(ctx.asked(/\/api\/albums\/one/).length, 1, "three taps, one read");
    assert.equal(tab(ctx, "albums").getAttribute("aria-current"), "page");

    const view = el(ctx, "albums-album");
    assert.ok(view.querySelector(".album-header.album-fade"), "the header in its style");
    assert.equal(view.querySelector(".album-title").textContent, "Harbor summer");
    assert.equal(view.querySelector(".album-header-img").style.objectPosition, "50% 30%", "cropped at its height");
    assert.deepEqual([...view.querySelectorAll(".phone-album-action")].map((b) => b.textContent), ["Slideshow", "People", "Download"]);
    assert.match(view.querySelector("#album-people").textContent, /Tern Holloway/);
    assert.deepEqual([...view.querySelectorAll(".phone-album-day h2")].map((h) => h.textContent.includes("2025")), [true, true]);
    assert.deepEqual([...view.querySelectorAll(".phone-album-photo")].map((b) => b.getAttribute("aria-label")), ["Photo 10", "Photo 11", "Photo 12"]);
    assert.ok(el(ctx, "albums-account").closest(".album-open"), "the picture gives the header the top");

    await ctx.press(view.querySelectorAll(".phone-album-photo")[1]);
    const show = ctx.document.querySelector(".slideshow");
    assert.ok(show && show.classList.contains("active"), "a photo did not open the slideshow");
    assert.match(show.querySelector(".slideshow-said").textContent, /Harbor summer · 2 of 3/);

    ctx.window.history.back();
    await settle(ctx);
    assert.ok(!show.classList.contains("active"), "Back left the slideshow over the shelves");
    assert.deepEqual(ctx.shelves(), ["Drafts", "Trips", "More albums"]);
  });

  test("Download asks the album's ZIP of this library once and says it started", async (t) => {
    const ctx = await phone(t);
    const clicked = [];
    ctx.window.HTMLAnchorElement.prototype.click = function () { clicked.push(this.getAttribute("href")); };
    await ctx.press(tab(ctx, "albums"));
    await ctx.press(ctx.tile("Pier days"));
    const download = [...el(ctx, "albums-album").querySelectorAll(".phone-album-action")].find((b) => b.textContent === "Download");
    click(ctx.window, download);
    await ctx.press(download);
    assert.deepEqual(clicked, ["/alpha/api/albums/download?id=1"], "one ZIP, made by the server, of this library");
    assert.match(el(ctx, "edit-toasts").textContent, /Download started/);
  });

  test("a reply that lands after another tab is not drawn", async (t) => {
    const ctx = await phone(t);
    let release = null;
    ctx.server.first(LIST, () => new Promise((resolve) => { release = () => resolve(OWNERS); }));
    await ctx.press(tab(ctx, "albums"));
    await ctx.press(tab(ctx, "today"));
    release();
    await settle(ctx);
    assert.deepEqual(shown(ctx), ["today"]);
    assert.deepEqual(ctx.titles(), [], "the shelves were drawn under Today");
  });

  test("another library is another page: its albums asked, its name on the band", async (t) => {
    const ctx = await phone(t, { url: "http://localhost:8090/beta/mobile.html" });
    await ctx.press(tab(ctx, "albums"));
    assert.equal(ctx.home().querySelector(".albums-band h1").textContent, "beta");
    assert.ok(ctx.asked(LIST).length > 0 && ctx.asked(LIST).every((u) => u.startsWith("/beta/")), "alpha's albums asked: " + ctx.asked(LIST));
  });
});
