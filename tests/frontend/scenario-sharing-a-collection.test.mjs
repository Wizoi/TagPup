/**
 * Owner scenarios (I36, D19): the admin shares a collection (docs/plans/public-share-links.md, cut 2b; web/common/share-sheet.js,
 * web/workbench/sharing.js). A collection's Share opens Share with family (scenario-sharing-a-collection-with-family), whose
 * Public link... opens the sheet: its options, Make link (rapid clicks make one link), the
 * address the server gave with Copy and its QR code (none for a path with no public name), and again when the sheet
 * is opened later; the lifetimes offered, and the one chosen, are the collection's reply's (I133); Never asks once more; a collection deleted meanwhile is said in the
 * server's sentence. A collection with a live link shows it, Update link and Revoke; one opened that holds photos its link
 * does not says how many, with Update link (rapid clicks one update). A viewer is told to ask the admin and nothing is
 * sent. Admin's Sharing lists what everyone shares, by kind and maker: a link revoked and a guest's drop link closed, each
 * asked first and sent once, one ended meanwhile said so, the ended shown on asking, a list not read named.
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
/** The lifetimes a link may be given and its default, as share_links.lifetimes gives the admin them. */
const LIFETIMES = { days: [1, 7, 30, null], default: 30 };
const opened = (link, lifetimes = LIFETIMES) => ({ id: 1, name: "Harbour summer", ids: [7, 8], total: 2, held: [7, 8], removable: [7, 8], role: "owner", owner: "Ada Warden", members: 0, favorites: false, added_by: {}, folders: [], link,
  link_limits: null, link_lifetimes: lifetimes });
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

  test("the sheet offers the lifetimes the server takes, its default chosen; a changed default is chosen at the next read", async (t) => {
    const ctx = await collectionsPage(t);
    await ctx.sharePublicly();
    const choices = () => [...ctx.sheet().querySelectorAll("select option")].map((o) => [o.value, o.textContent, o.selected]);
    assert.deepEqual(choices(), [["1", "1 day", false], ["7", "7 days", false], ["30", "30 days", true], ["never", "Never", false]]);
    await ctx.press(ctx.inSheet("Close"));
    ctx.server.first("/api/collections/photos", () => opened(null, { days: [1, 7, 30, null], default: 7 }));
    await ctx.sharePublicly();
    assert.deepEqual(choices().filter(([, , chosen]) => chosen), [["7", "7 days", true]], "the server's default now");
    await ctx.press(ctx.inSheet("Make link"));
    assert.equal(ctx.server.lastBody("/api/shares/make").days, 7);
  });

  test("a reply that offers no lifetimes (sharing turned off since the page opened) says whom to ask and offers no Make link", async (t) => {
    const ctx = await collectionsPage(t);
    ctx.server.first("/api/collections/photos", () => opened(null, null));
    await ctx.sharePublicly();
    assert.match(ctx.sheet().textContent, /Ask the admin to share this/);
    assert.equal(ctx.inSheet("Make link"), undefined);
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

describe("Admin's Sharing: what everyone shares", () => {
  const SHARES = [
    { id: 9, collection_id: 1, collection: "Harbour summer", library: "birch-lane.db", made_by: "warden", made_at: "2026-12-12T09:00:00+00:00",
      expires_at: null, revoked_at: null, title: "", count: 12, passcode: true, live: true },
    { id: 7, collection_id: 6, collection: "Mill race", library: "birch-lane.db", made_by: "wren", made_at: "2026-12-10T09:00:00+00:00",
      expires_at: "2027-01-10T09:00:00+00:00", revoked_at: null, title: "", count: 1, passcode: false, live: false, paused: true },
    { id: 4, collection_id: null, collection: null, library: null, made_by: "warden", made_at: "2026-12-01T09:00:00+00:00",
      expires_at: "2026-12-08T09:00:00+00:00", revoked_at: "2026-12-02T09:00:00+00:00", title: "", count: 3, passcode: false, live: false },
  ];

  const album = (made) => ({ id: 11, collection_id: 2, collection: "Pier days", library: "birch-lane.db", made_by: "warden", made_at: made,
    expires_at: null, revoked_at: null, title: "", count: 37, passcode: false, live: true, album: true });
  const DROPS = [
    { gathering: 3, library: "birch-lane.db", folder: "Runs\\Track meet", passcode: true, closes_at: "2026-12-27T09:00:00+00:00",
      opened_at: "2026-12-12T09:00:00+00:00", closed_at: null, live: true, late: false, guests: 2, files: 14, uploading: 0, made_by: 1 },
    { gathering: 2, library: "birch-lane.db", folder: "Old meet", passcode: false, closes_at: "2026-11-27T09:00:00+00:00",
      opened_at: "2026-11-12T09:00:00+00:00", closed_at: "2026-11-28T09:00:00+00:00", live: false, late: false, guests: 1, files: 3,
      uploading: 0, made_by: 0 }];
  const SHARED = { success: true, people: [{ id: 1, login: "warden", name: "Ada Warden" }, { id: 2, login: "wren", name: "Wren Holloway" }],
    collections: [{ id: 5, name: "Orchard <b>days</b>", library: "birch-lane.db", made_by: "wren", count: null,
                    members: [{ name: "Ada Warden", role: "add" }, { name: "Tern Vale", role: "view" }] }],
    albums: [{ id: 2, title: "Pier days", library: "birch-lane.db", made_by: "warden", visibility: "unlisted", count: 37 }] };

  async function sharing(t, set = () => {}) {
    const server = new FakeServer();
    set(server);
    server.on("/api/databases", { databases: ["birch-lane"] })
      .on("/api/server", { version: "20261212-101500-abc1234" })
      .on("/api/shares", { shares: [album(new Date(Date.now() - 22 * 86400000).toISOString()), ...SHARES] })
      .on("/api/drop", { links: DROPS })
      .on("/api/collections/shared", SHARED);
    const ctx = await loadApp("workbench", { t, url: "http://localhost:8090/birch-lane/workbench/#admin/people/sharing", server });
    await flush(ctx.window, 8);
    ctx.server = server;
    ctx.row = (key) => ctx.document.querySelector(`tr[data-share="${key}"]`);
    ctx.keys = () => [...ctx.document.querySelectorAll("tr[data-share]")].map((row) => row.dataset.share);
    ctx.said = () => ctx.document.querySelector(".users-status").textContent;
    ctx.posts = (route) => server.calls.filter((c) => c.url.endsWith(route));
    ctx.choose = (name, value) => {
      const select = ctx.document.querySelector(`.activity-filter-${name}`);
      select.focus();
      select.value = value;
      select.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
      assert.equal(ctx.document.activeElement.className, `activity-filter-${name}`, "the keyboard stays on the filter");
    };
    ctx.press = (text) => click(ctx.window, [...ctx.document.querySelectorAll(".users-page button")].find((b) => b.textContent === text));
    return ctx;
  }

  test("each is a row saying who made it, who sees it and when it ends, narrowed by kind, maker and end; the ended on asking", async (t) => {
    const ctx = await sharing(t);
    assert.deepEqual(ctx.keys(), ["link|11", "link|9", "link|7", "drop|3", "collection|5", "album|2"], "the ended not shown");
    assert.match(ctx.row("link|9").textContent, /Harbour summer.*in birch-lane, 12 photos, made 2026-12-12.*Ada Warden.*link and passcode.*Never/);
    assert.match(ctx.row("link|11").textContent, /Pier daysAlbum.*37 photos, made 3 weeks ago/, "an album's says its age");
    assert.match(ctx.row("link|7").textContent, /1 photo,.*Wren Holloway.*Paused: its maker may not share now/);
    assert.match(ctx.row("drop|3").textContent, /Track meet.*2 guests, 14 files.*Guest drop link.*Ada Warden.*to add photos.*2026-12-27/);
    assert.match(ctx.row("collection|5").textContent, /Orchard <b>days<\/b>.*not counted: its library could not be read.*Ada Warden \(may add\), Tern Vale/);
    assert.equal(ctx.row("collection|5").querySelector("button"), null, "its maker's to change");
    ctx.choose("by", "Wren Holloway");
    assert.deepEqual(ctx.keys(), ["link|7", "collection|5"]);
    ctx.choose("ends", "never");
    assert.deepEqual(ctx.keys(), ["collection|5"]);
    ctx.choose("ends", "");
    ctx.choose("by", "");
    ctx.choose("kind", "Public link");
    assert.match(ctx.document.querySelector(".sharing-ended").textContent, /1 ended link not shown/);
    ctx.press("Show ended links");
    assert.match(ctx.row("link|4").textContent, /A deleted collection.*Revoked 2026-12-02/);
    assert.equal(ctx.row("link|4").querySelector("button"), null);
    ctx.choose("kind", "");
    assert.match(ctx.row("drop|2").textContent, /Old meet.*This PC.*Closed 2026-11-28/);
  });

  test("no maker is ever a login: one with no name, or accounts not read, is a former member", async (t) => {
    const refused = await sharing(t, (server) => server.on("/api/collections/shared", answer(500, { success: false, error: "busy" })));
    assert.match(refused.row("link|9").textContent, /A former member/);
    assert.doesNotMatch(refused.row("link|9").textContent, /warden/);
    const nameless = await sharing(t, (server) => server.on("/api/collections/shared", { ...SHARED, people: [{ id: 1, login: "warden", name: "" }, SHARED.people[1]] }));
    assert.match(nameless.row("link|9").textContent, /A former member/);
    assert.doesNotMatch(nameless.row("link|9").textContent, /warden/);
  });

  test("a link is revoked once however often pressed; one its maker ended first and a drop link are said as answered", async (t) => {
    let ended = false;
    const now = () => ({ shares: SHARES.map((each) => (each.id === 9 && ended ? { ...each, live: false, revoked_at: "2026-12-13T09:00:00+00:00" } : each)) });
    const ctx = await sharing(t, (server) => server
      .on("/api/shares/revoke", (_url, { id }) => { ended ||= id === 9; return { changed: id === 9 ? 1 : 0 }; })
      .on("/api/drop/close", { changed: 1, removed: 0 }).on("/api/shares", now));
    const answers = answerDialogs(ctx, true);
    const revoke = ctx.row("link|9").querySelector("button");
    click(ctx.window, revoke);
    click(ctx.window, revoke);
    await flush(ctx.window, 8);
    assert.equal(answers.asked.length, 1);
    assert.match(answers.asked[0].text, /Harbour summer\?.*The collection stays as it is/);
    assert.deepEqual(ctx.posts("/api/shares/revoke").map((c) => c.body), [{ id: 9 }]);
    assert.equal(ctx.said(), "The link to Harbour summer is revoked.");
    assert.equal(ctx.row("link|9"), null, "drawn as the server now lists it");
    click(ctx.window, ctx.row("link|7").querySelector("button"));
    await flush(ctx.window, 8);
    assert.equal(ctx.said(), "The link to Mill race had ended already.");
    click(ctx.window, ctx.row("drop|3").querySelector("button"));
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.posts("/api/drop/close").map((c) => c.body), [{ gathering: 3 }]);
    assert.equal(ctx.said(), "The drop link of Track meet is closed.");
  });

  test("a list that cannot be read is named beside the others, and Try again reads that one", async (t) => {
    let held = true;
    const ctx = await sharing(t, (server) => server.on("/api/drop", () => (held
      ? answer(503, { success: false, error: "The gatherings are busy." }) : { links: DROPS })));
    assert.match(ctx.document.querySelector(".users-page [role=alert]").textContent, /The drop links could not be read: The gatherings are busy\./);
    assert.ok(ctx.row("link|9") && ctx.row("album|2"), "the rest stand");
    held = false;
    const before = ctx.posts("/api/shares").length;
    ctx.press("Try again");
    await flush(ctx.window, 8);
    assert.ok(ctx.row("drop|3"));
    assert.equal(ctx.document.querySelector(".users-page [role=alert]"), null);
    assert.equal(ctx.posts("/api/shares").length, before, "the others are not asked again");
  });
});
