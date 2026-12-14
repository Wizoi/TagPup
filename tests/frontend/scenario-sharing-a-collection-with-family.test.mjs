/**
 * Owner scenario (V45): a person shares a collection with family (docs/plans/shared-collections.md; web/common/
 * collection-members.js, web/tagpup/collections-page.js, mobile-collections.js). The owner's Share opens Share with
 * family: the accounts that have this library, each Not shared, Can view or Can add; a change is one write, the
 * server's list drawn after, its count said; a second change while one is sent sends nothing. Shared with me lists the
 * collections others share, with the owner's name; one opened by a member who can add has no Share, says whose it is,
 * offers Remove only on what they added, and says "Added by" under it. On the phone, Shared with me follows the person's
 * own and a shared collection opened hides Share. Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock } from "./harness.mjs";
import { PHONE_PAGE, el, settle, tab, phoneCard } from "./phone-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const LIST = /\/api\/collections(\?|$)/;
const LISTED = {
  collections: [{ id: 1, name: "Harbour summer", count: 2, cover: null, favorites: false, members: 1 }],
  shared: [{ id: 5, name: "Lake trip", count: 2, cover: null, owner: "Tern Holloway", role: "add" }],
};
const FAMILY = [{ login: "tern", name: "Tern Holloway" }, { login: "wren", name: "Wren Holloway" }];
const LAKE = { id: 5, name: "Lake trip", ids: [7, 8], total: 2, held: [7, 8], removable: [8], role: "add", owner: "Tern Holloway",
  members: 0, favorites: false, added_by: { 8: "Wren Holloway" }, folders: [], link: null };
const asked = (url, name) => new URL(url, "http://localhost").searchParams.get(name);
const cardsOf = (url) => ({ cards: asked(url, "ids").split(",").map(Number)
  .map((id) => ({ id, thumb: `/api/photo-thumb?id=${id}&v=1`, mtime: 1, media: "photo", title: `Photo ${id}` })) });

async function desktop(t) {
  let members = [{ login: "tern", name: "Tern Holloway", role: "view" }];
  let release = null;
  const server = new FakeServer()
    .on("/api/databases", { databases: ["birch-lane"] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/collections/members", (url, body) => {
      if (!body) return { members, family: FAMILY };
      return new Promise((resolve) => {
        release = () => {
          members = [...members.filter((m) => m.login !== body.login), ...(body.role ? [{ login: body.login, name: "Wren Holloway", role: body.role }] : [])];
          resolve({ changed: 1 });
        };
      });
    })
    .on("/api/collections/photos", () => LAKE)
    .on(LIST, LISTED)
    .on("/api/library/cards", cardsOf);
  const before = (window) => window.localStorage.setItem("tagpup.library", "birch-lane");
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/birch-lane/#collections", server, before });
  await flush(ctx.window, 8);
  const page = ctx.document.getElementById("collections-page");
  const card = (name) => [...page.querySelectorAll(".recent-card")].find((c) => c.querySelector(".recent-name").textContent === name);
  return Object.assign(ctx, { page, card, release: () => release(),
    press: async (element) => { click(ctx.window, element); await flush(ctx.window, 8); },
    button: (name, words) => [...card(name).querySelectorAll("button")].find((b) => b.textContent === words),
    sheet: () => ctx.document.querySelector(".members-sheet"),
    choice: (name) => [...ctx.document.querySelectorAll(".members-row")].find((row) => row.textContent.startsWith(name)).querySelector("select"),
    posted: () => server.calls.filter((c) => c.url.includes("/api/collections/members") && c.method === "POST") });
}

function choose(ctx, select, value) {
  select.value = value;
  select.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
}

describe("Share with family", () => {
  test("the owner picks who may view or add: one write a change, the server's list drawn and its count said", async (t) => {
    const ctx = await desktop(t);
    assert.match(ctx.card("Harbour summer").textContent, /shared with 1/);
    await ctx.press(ctx.button("Harbour summer", "Share"));
    assert.ok(ctx.sheet(), "Share opened no family sheet");
    assert.deepEqual([...ctx.sheet().querySelectorAll(".members-row span")].map((s) => s.textContent), ["Tern Holloway", "Wren Holloway"]);
    assert.equal(ctx.choice("Tern Holloway").value, "view");
    assert.equal(ctx.choice("Wren Holloway").value, "");
    choose(ctx, ctx.choice("Wren Holloway"), "add");
    await flush(ctx.window, 4);
    assert.ok(ctx.choice("Tern Holloway").disabled, "the choices held while the change is sent");
    choose(ctx, ctx.choice("Tern Holloway"), "");
    await flush(ctx.window, 4);
    assert.equal(ctx.posted().length, 1, "a change while one is sent sent another");
    assert.deepEqual(ctx.server.lastBody("/api/collections/members"), { id: 1, login: "wren", role: "add" });
    ctx.release();
    await flush(ctx.window, 8);
    assert.equal(ctx.choice("Wren Holloway").value, "add", "the server's list drawn");
    assert.equal(ctx.sheet().querySelector(".share-said").textContent, "Wren Holloway can add now.");
    assert.ok([...ctx.sheet().querySelectorAll("button")].some((b) => b.textContent === "Public link..."));
  });

  test("Shared with me: the owner's name, and one opened offers Remove only on what the person added", async (t) => {
    const ctx = await desktop(t);
    const group = ctx.page.querySelector(".collections-group");
    assert.equal(group && group.textContent, "Shared with me");
    assert.match(ctx.card("Lake trip").textContent, /Tern Holloway's/);
    assert.equal(ctx.card("Lake trip").querySelector(".recent-actions"), null, "a shared one is not the person's to rename or delete");
    await ctx.press(ctx.card("Lake trip").querySelector(".recent-cover"));
    assert.equal(ctx.document.getElementById("collections-share").hidden, true, "Share is the owner's");
    assert.equal(ctx.document.getElementById("collections-meta").textContent, "2 photos · Tern Holloway's · you can add");
    assert.equal(ctx.button("Photo 7", "Remove"), undefined, "the owner's photo offered Remove");
    assert.ok(ctx.button("Photo 8", "Remove"));
    assert.match(ctx.card("Photo 8").textContent, /Added by Wren Holloway/);
  });
});

describe("Shared with me on the phone", () => {
  test("follows the person's own, and a shared collection opened hides Share", async (t) => {
    const server = new FakeServer()
      .on("/api/databases", { databases: ["alpha"] })
      .on("/api/collections/photos", () => LAKE)
      .on(LIST, LISTED)
      .on("/api/library/ids", () => ({ ids: [1], total: 1, of: 1, videos: [] }))
      .on("/api/library/cards", (url) => ({ cards: asked(url, "ids").split(",").map(Number).map((id) => phoneCard(id, { title: `Photo ${id}` })) }))
      .on("/api/tags", []).on("/api/people", []);
    const ctx = await loadApp("phone", { t, server, url: PHONE_PAGE });
    const press = async (element) => { click(ctx.window, element); await settle(ctx); };
    await press(tab(ctx, "collections"));
    const list = el(ctx, "collections-list");
    assert.deepEqual([...list.children].map((child) => child.querySelector("b")?.textContent || child.textContent),
      ["Harbour summer", "Shared with me", "Lake trip"]);
    assert.match(list.textContent, /Tern Holloway's/);
    await press([...list.querySelectorAll(".collections-tile")].find((b) => b.querySelector("b").textContent === "Lake trip"));
    assert.ok(el(ctx, "collections-share").classList.contains("hidden"), "Share is the owner's");
    assert.match(el(ctx, "collections-said").textContent, /Tern Holloway's collection: you can add to it/);
  });
});
