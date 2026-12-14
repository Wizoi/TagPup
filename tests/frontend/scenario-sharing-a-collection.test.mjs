/**
 * Owner scenario (I36): the admin shares a collection (docs/plans/public-share-links.md, cut 2b; web/common/share-sheet.js,
 * web/workbench/links.js). A collection's Share opens Share with family (scenario-sharing-a-collection-with-family), whose
 * Public link... opens the sheet: its options, Make link (rapid clicks make one link), the
 * address the server gave with Copy and its QR code (none for a path with no public name), and again when the sheet
 * is opened later; Never asks once more; a collection deleted meanwhile is said in the
 * server's sentence. A collection with a live link shows it, Update link and Revoke; one opened that holds photos its link
 * does not says how many, with Update link (rapid clicks one update). A viewer is told to ask the admin and nothing is
 * sent. The workbench's Public links lists the live links with Revoke (asked first) and the ended ones greyed.
 * Fictional names only.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock, answer, answerDialogs } from "./harness.mjs";
import { qrMatrix, QR_QUIET_ZONE } from "../../web/common/qr.js";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const KEPT = [{ id: 1, name: "Harbour summer", count: 2, cover: null, holding: 0 }];
const LINK = { id: 9, made_at: "2026-12-12T09:00:00+00:00", expires_at: "2027-01-11T09:00:00+00:00", title: "Harbour",
               passcode: true, show_name: false, updated_at: null, count: 2, new: 3 };
const opened = (link) => ({ id: 1, name: "Harbour summer", ids: [7, 8], total: 2, held: [7, 8], removable: [7, 8], role: "owner", owner: "Ada Warden", members: 0, favorites: false, added_by: {}, folders: [], link });
const MADE = { id: 9, token: "t", path: "/s/t", address: "https://photos.example.org/s/t", note: null, count: 2,
               expires_at: "2027-01-11T09:00:00+00:00", passcode: false };

async function collectionsPage(t, { link = null, can = null, made = MADE } = {}) {
  let shared = link;
  const server = new FakeServer()
    .on("/api/databases", { databases: ["birch-lane"] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/shares/address", { id: 9, token: "t", path: "/s/t", address: "https://photos.example.org/s/t", note: null })
    .on("/api/shares/make", () => { shared = made.error ? null : { ...LINK, passcode: false, new: 0 }; return made; })
    .on("/api/shares/update", { added: 3, removed: 0, count: 5 })
    .on("/api/collections/photos", () => opened(shared))
    .on("/api/collections/members", { members: [], family: [] })
    .on(/\/api\/collections(\?|$)/, { shared: [], collections: KEPT })
    .on("/api/library/cards", { cards: [] });
  if (can) server.first("/api/me", { success: true, this_pc: false, role: "viewer", can });
  const before = (window) => window.localStorage.setItem("tagpup.library", "birch-lane");
  const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/birch-lane/#collections", server, before });
  await flush(ctx.window, 8);
  const press = async (element) => { click(ctx.window, element); await flush(ctx.window, 8); };
  const sheet = () => ctx.document.querySelector(".share-sheet");
  const inSheet = (words) => [...sheet().querySelectorAll("button")].find((b) => b.textContent === words);
  const share = () => [...ctx.document.querySelectorAll("#collections-page .recent-card button")].find((b) => b.textContent === "Share");
  const posted = (route) => server.calls.filter((c) => c.url.endsWith(route) && c.method === "POST");
  /** The tile's Share, then the family sheet's Public link... */
  const sharePublicly = async () => {
    await press(share());
    await press([...ctx.document.querySelectorAll(".members-sheet button")].find((b) => b.textContent === "Public link..."));
  };
  return Object.assign(ctx, { press, sheet, inSheet, share, posted, sharePublicly });
}

/** The dark modules the sheet's QR code draws, as a matrix, or null when it shows none. */
function drawnCode(sheet) {
  const svg = sheet.querySelector(".share-qr svg");
  if (!svg) return null;
  const side = Number(svg.getAttribute("viewBox").split(" ")[2]) - 2 * QR_QUIET_ZONE;
  const drawn = Array.from({ length: side }, () => new Array(side).fill(false));
  for (const rect of [...svg.querySelectorAll("rect")].slice(1)) {
    const x = Number(rect.getAttribute("x")) - QR_QUIET_ZONE, y = Number(rect.getAttribute("y")) - QR_QUIET_ZONE;
    for (let c = x; c < x + Number(rect.getAttribute("width")); c++) drawn[y][c] = true;
  }
  return drawn;
}

describe("Share publicly, a collection's sheet", () => {
  test("Make link: rapid clicks make one link, and the address the server gave is shown with Copy", async (t) => {
    const ctx = await collectionsPage(t);
    await ctx.sharePublicly();
    const make = ctx.inSheet("Make link");
    click(ctx.window, make);
    click(ctx.window, make);
    await flush(ctx.window, 8);
    assert.equal(ctx.posted("/api/shares/make").length, 1);
    assert.deepEqual(ctx.server.lastBody("/api/shares/make"),
      { collection: 1, title: "Harbour summer", days: 30, show_name: false, passcode: null });
    assert.equal(ctx.sheet().querySelector(".share-address").value, "https://photos.example.org/s/t");
    assert.ok(ctx.inSheet("Copy") && ctx.inSheet("Revoke") && ctx.inSheet("Update link"));
    assert.equal(ctx.server.calls.filter((c) => c.url.includes("/api/shares/address")).length, 0, "the made address, not asked again");
    assert.deepEqual(drawnCode(ctx.sheet()), qrMatrix("https://photos.example.org/s/t"), "the QR code of exactly the address shown");
    assert.equal(ctx.sheet().querySelector(".share-qr figcaption").textContent, "Scan to open");
  });

  test("with no public name the path is shown with its note, and no QR code: a path opens nothing on another phone", async (t) => {
    const ctx = await collectionsPage(t, { made: { ...MADE, address: null, note: "There is no public name yet." } });
    await ctx.sharePublicly();
    await ctx.press(ctx.inSheet("Make link"));
    assert.equal(ctx.sheet().querySelector(".share-address").value, "/s/t");
    assert.equal(drawnCode(ctx.sheet()), null);
    assert.equal(ctx.sheet().querySelector(".share-qr"), null);
  });

  test("a shared collection's sheet opened later shows its address again with Copy", async (t) => {
    const ctx = await collectionsPage(t, { link: LINK });
    await ctx.sharePublicly();
    assert.equal(ctx.sheet().querySelector(".share-address").value, "https://photos.example.org/s/t");
    assert.ok(ctx.inSheet("Copy") && ctx.inSheet("Update link") && ctx.inSheet("Revoke"));
    assert.ok(ctx.server.calls.some((c) => c.url.includes("/api/shares/address?id=9") && c.method === "GET"));
    assert.deepEqual(drawnCode(ctx.sheet()), qrMatrix("https://photos.example.org/s/t"));
  });

  test("a live link whose address cannot be made again says the server's sentence", async (t) => {
    const ctx = await collectionsPage(t, { link: LINK });
    ctx.server.first("/api/shares/address", answer(400, { success: false, error: "This link's address cannot be made again here" }));
    await ctx.sharePublicly();
    assert.equal(ctx.sheet().querySelector(".share-address"), null);
    assert.match(ctx.sheet().textContent, /cannot be made again here/);
  });

  test("Make link on a collection another tab shared meanwhile: told, and the sheet shows the link there is", async (t) => {
    const ctx = await collectionsPage(t);
    let reads = 0;
    ctx.server.first("/api/collections/photos", () => opened(reads++ === 0 ? null : LINK));
    ctx.server.first("/api/shares/make", answer(409, { success: false, error: "This collection has a live link already" }));
    await ctx.sharePublicly();
    await ctx.press(ctx.inSheet("Make link"));
    assert.match(ctx.sheet().querySelector(".share-said").textContent, /has a live link already/);
    assert.equal(ctx.sheet().querySelector(".share-address").value, "https://photos.example.org/s/t");
    assert.ok(ctx.inSheet("Update link") && ctx.inSheet("Revoke") && !ctx.inSheet("Make link"));
  });

  test("Never asks once more, and a short passcode is refused before anything is sent", async (t) => {
    const ctx = await collectionsPage(t);
    await ctx.sharePublicly();
    const howLong = ctx.sheet().querySelector("select");
    howLong.value = "never";
    const answers = answerDialogs(ctx, false);
    await ctx.press(ctx.inSheet("Make link"));
    assert.match(answers.asked[0].text, /never ends/);
    assert.equal(ctx.posted("/api/shares/make").length, 0, "cancelled: nothing made");
    answers.answer = true;
    await ctx.press(ctx.inSheet("Make link"));
    assert.equal(ctx.server.lastBody("/api/shares/make").days, null);
  });

  test("a collection deleted while its sheet is open: Make link says the server's sentence", async (t) => {
    const ctx = await collectionsPage(t, { made: answer(404, { success: false, error: "There is no such collection" }) });
    await ctx.sharePublicly();
    await ctx.press(ctx.inSheet("Make link"));
    assert.match(ctx.sheet().querySelector(".share-said").textContent, /There is no such collection/);
  });

  test("a shared collection opened says how many new photos, and Update link sends once", async (t) => {
    const ctx = await collectionsPage(t, { link: LINK });
    await ctx.press(ctx.document.querySelector("#collections-page .recent-cover"));
    assert.equal(ctx.document.getElementById("collections-shared").hidden, false);
    assert.match(ctx.document.getElementById("collections-shared-said").textContent, /3 new photos since you shared/);
    const update = ctx.document.getElementById("collections-update");
    click(ctx.window, update);
    click(ctx.window, update);
    await flush(ctx.window, 8);
    assert.equal(ctx.posted("/api/shares/update").length, 1);
    assert.deepEqual(ctx.server.lastBody("/api/shares/update"), { id: 9 });
    assert.match(ctx.document.getElementById("collections-said").textContent, /3 added, 0 taken out/);
  });

  test("a viewer is told to ask the admin, and nothing is sent", async (t) => {
    const ctx = await collectionsPage(t, { can: ["view"] });
    const answers = answerDialogs(ctx, true);
    await ctx.sharePublicly();
    assert.match(answers.asked[0].text, /Ask the admin to share this/);
    assert.equal(ctx.sheet(), null);
    assert.equal(ctx.server.calls.filter((c) => c.url.includes("/api/shares")).length, 0);
  });
});

describe("Public links, the workbench's list", () => {
  const SHARES = [
    { id: 9, collection_id: 1, collection: "Harbour summer", library: "birch-lane.db", made_by: "warden", made_at: "2026-12-12T09:00:00+00:00",
      expires_at: null, revoked_at: null, title: "", count: 12, passcode: true, live: true },
    { id: 4, collection_id: null, collection: null, library: null, made_by: "warden", made_at: "2026-12-01T09:00:00+00:00",
      expires_at: "2026-12-08T09:00:00+00:00", revoked_at: "2026-12-02T09:00:00+00:00", title: "", count: 3, passcode: false, live: false },
  ];

  test("lists the live with Revoke, asked first and posted once, and the ended greyed below", async (t) => {
    const server = new FakeServer()
      .on("/api/databases", { databases: ["birch-lane"] })
      .on("/api/server", { version: "20261212-101500-abc1234" })
      .on("/api/shares/revoke", { changed: 1 })
      .on("/api/shares", { shares: SHARES });
    const ctx = await loadApp("workbench", { t, url: "http://localhost:8090/birch-lane/workbench/#links", server });
    await flush(ctx.window, 8);
    const live = ctx.document.querySelector('tr[data-link="9"]');
    assert.match(live.textContent, /Harbour summer.*warden.*12.*2026-12-12.*Never.*Yes/);
    const ended = ctx.document.querySelector('tr[data-link="4"]');
    assert.ok(ended.classList.contains("links-ended"));
    assert.match(ended.textContent, /A deleted collection.*Revoked 2026-12-02.*No/);
    assert.equal(ended.querySelector("button"), null);
    const answers = answerDialogs(ctx, true);
    const revoke = live.querySelector("button");
    click(ctx.window, revoke);
    click(ctx.window, revoke);
    await flush(ctx.window, 8);
    assert.equal(answers.asked.length, 1);
    assert.equal(server.calls.filter((c) => c.url.endsWith("/api/shares/revoke")).length, 1);
    assert.deepEqual(server.lastBody("/api/shares/revoke"), { id: 9 });
    assert.match(ctx.document.querySelector(".links-status").textContent, /is revoked/);
  });

  test("an album's link is marked Album, never expires, and shows its age and the photos it shows now", async (t) => {
    const made = new Date(Date.now() - 22 * 86400000).toISOString();
    const album = { id: 11, collection_id: 2, collection: "Pier days", library: "birch-lane.db", made_by: "warden", made_at: made,
      expires_at: null, revoked_at: null, title: "", count: 37, passcode: false, live: true, album: true };
    const server = new FakeServer()
      .on("/api/databases", { databases: ["birch-lane"] })
      .on("/api/server", { version: "20261212-101500-abc1234" })
      .on("/api/shares", { shares: [album, ...SHARES] });
    const ctx = await loadApp("workbench", { t, url: "http://localhost:8090/birch-lane/workbench/#links", server });
    await flush(ctx.window, 8);
    const row = ctx.document.querySelector('tr[data-link="11"]');
    assert.equal(row.querySelector(".links-album").textContent.trim(), "Album");
    assert.match(row.textContent, /Pier days.*37.*made 3 weeks ago.*Never/);
    assert.equal(ctx.document.querySelector('tr[data-link="9"] .links-album'), null, "a collection's link is not marked");
    assert.doesNotMatch(ctx.document.querySelector('tr[data-link="9"]').textContent, /ago/);
  });
});
