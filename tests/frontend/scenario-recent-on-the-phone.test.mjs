/**
 * Owner scenario (V47): Recent on the phone (web/tagpup/mobile-recent.js; docs/plans/recent-redesign.md, cut B). After a
 * day out the owner taps Recent, the tab beside Today, to see the new folders pop: the newest one large at the top with its
 * title, dates and count, the cloud's chips in a row, then a card a folder. A chip narrows the folders and Show more asks
 * the next page of the narrowed list; a card opens the folder's own photos in the Grid and Back is Recent again, drawn at
 * once; Slideshow and Share are offered where the desktop offers them (no slideshow for a folder of clips alone).
 *
 * - Rapid presses of Recent are one step and one read; Back from Recent is Today.
 * - A read that fails says so with Try again, which reads again; the page is never blank.
 * - A slow reply landing after a newer ask (a chip pressed meanwhile) is not drawn.
 * - Another library chosen while Recent is open is another page: nothing of the first is drawn on it.
 *
 * The reply is the desktop's (scenario-recent); every name is made up, the real library is photographs of real people,
 * many of them minors. Native backslash paths.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, click, closeAllApps, testClock, answer, pageExports } from "./harness.mjs";
import { PHONE_PAGE, el, shown, settle, tab, pill, pageState } from "./phone-page.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const pick = (id, kind = "photo") => ({ id, kind, path: `D:\\Pictures\\x\\${id}.jpg`, taken: "2026:12:09 20:00:00",
  thumb: `/api/photo-thumb?id=${id}&v=1`, width: 800, height: 600, mtime: 1, faces: 0, focus: null, people: [] });

function folder(n, name, newest, picks) {
  return { path: `D:\\Pictures\\${name}`, name, title: name.replace(/^\d{4}-\d{2}-\d{2} - /, ""), count: 10 + n,
    newest, oldest: newest, picks, more: 10 + n - picks.length };
}

/** Sixteen folders, newest first: the third holds clips alone; Wren is in fourteen, all but the second and third. */
const FOLDERS = [
  folder(0, "2026-12-09 - Lantern walk", "2026:12:09 20:27:46", [pick(41), pick(40)]),
  folder(1, "Autumn regatta", "2026:12:02 11:00:00", [pick(7)]),
  folder(2, "2026-11-30 - Puddles", "2026:11:30 09:00:00", [pick(5, "video")]),
  ...Array.from({ length: 13 }, (_, i) => folder(3 + i, `2026-10-${String(20 - i).padStart(2, "0")} - Trail ${i + 1}`,
    `2026:10:${String(20 - i).padStart(2, "0")} 10:00:00`, [pick(100 + i)])),
];
const WRENS = FOLDERS.filter((_, i) => i !== 1 && i !== 2);
const CLOUD = { total: 30, items: [
  { kind: "person", person: "id:9", name: "Wren Halloway", tag: "People/Wren Halloway", count: 6, score: 4,
    source: { kind: "person", value: "People/Wren Halloway", recursive: false } },
  { kind: "tag", tag: "Trips/Coast", count: 3, score: 1, source: { kind: "keyword_only", value: "Trips/Coast", recursive: false } },
] };

/** The reply to `url` as the server makes it of FOLDERS (tagpup.services.recent.folders): limit, offset, among. */
function recentReply(url) {
  const q = new URL(url, "http://localhost").searchParams;
  const limit = Number(q.get("limit"));
  const offset = Number(q.get("offset") || 0);
  const among = q.get("among");
  const held = among ? (JSON.parse(among).value === "People/Wren Halloway" ? WRENS : []) : FOLDERS;
  return { folders: held.slice(offset, offset + limit), people: [], more: held.length > offset + limit, offset, limit,
    cloud: offset || among ? null : CLOUD };
}

const asked = (ctx) => ctx.server.urls().filter((u) => u.includes("/api/library/recent-folders"))
  .map((u) => new URL(u, "http://localhost").searchParams);
const cards = (ctx) => [...el(ctx, "recent-list").querySelectorAll(".recent-card")];
const names = (ctx) => cards(ctx).map((card) => card.querySelector(".recent-name").textContent);
const topTitle = (ctx) => (el(ctx, "recent-top").querySelector(".recent-top-title") || { textContent: "" }).textContent;
const chips = (ctx) => [...el(ctx, "recent-chips").querySelectorAll(".today-chip")];
const hidden = (ctx, id) => el(ctx, id).classList.contains("hidden");

async function press(ctx, element) {
  click(ctx.window, element);
  await settle(ctx);
}

async function phone(t, recent = recentReply) {
  const server = new FakeServer()
    .on("/api/databases", { databases: ["alpha", "beta"] })
    .on("/api/library/recent-folders", recent)
    .on("/api/library/ids", { ids: [41, 40], total: 2, of: 2, videos: [] })
    .on("/api/library/cards", { cards: [] });
  const ctx = await loadApp("phone", { t, server, url: PHONE_PAGE });
  await settle(ctx);
  return ctx;
}

describe("Recent on the phone", () => {
  test("the tab beside Today: the newest folder large, the chips, a card a folder; rapid presses one step, Back is Today", async (t) => {
    const ctx = await phone(t);
    const steps = ctx.window.history.length;
    for (let i = 0; i < 3; i += 1) click(ctx.window, tab(ctx, "recent"));
    await settle(ctx);

    assert.deepEqual(shown(ctx), ["recent"]);
    assert.equal(tab(ctx, "recent").getAttribute("aria-current"), "page");
    assert.equal(ctx.window.history.length, steps + 1, "three presses, one step");
    assert.equal(asked(ctx).length, 1, "and one read");
    assert.equal(asked(ctx)[0].get("limit"), "12");

    assert.equal(topTitle(ctx), "Lantern walk", "the newest folder, its name without the date");
    assert.match(el(ctx, "recent-top").textContent, /Newest/);
    assert.match(el(ctx, "recent-top").textContent, /Dec 9, 2026 · 10 photos/);
    assert.deepEqual(names(ctx).slice(0, 2), ["Autumn regatta", "Puddles"], "the rest a card each, newest first");
    assert.equal(cards(ctx).length, 11);
    assert.deepEqual(chips(ctx).map((c) => c.textContent), ["Wren Halloway", "Coast"], "a person by name, a keyword by its leaf");
    assert.ok(!hidden(ctx, "recent-more"), "more folders after these");

    const actions = (card) => [...card.querySelectorAll(".recent-actions button")].map((b) => b.textContent);
    assert.deepEqual([...el(ctx, "recent-top").querySelectorAll(".recent-actions button")].map((b) => b.textContent), ["Slideshow", "Share"]);
    assert.deepEqual(actions(cards(ctx)[0]), ["Slideshow", "Share"]);
    assert.deepEqual(actions(cards(ctx)[1]), ["Share"], "a folder of clips alone offers no slideshow");

    ctx.window.history.back();
    await settle(ctx);
    assert.deepEqual(shown(ctx), ["today"]);
    assert.equal(tab(ctx, "today").getAttribute("aria-current"), "page");
  });

  test("a card opens its folder's own photos in the Grid; Back is Recent drawn at once, read again", async (t) => {
    const ctx = await phone(t);
    await press(ctx, tab(ctx, "recent"));
    await press(ctx, cards(ctx)[0].querySelector(".recent-card-cover"));

    assert.deepEqual(shown(ctx), ["grid"]);
    const view = pageState(ctx).place;
    assert.deepEqual([view.kind, view.value, view.recursive], ["folder", "D:\\Pictures\\Autumn regatta", false]);

    let release;
    ctx.server.first("/api/library/recent-folders", (url) => new Promise((resolve) => { release = () => resolve(recentReply(url)); }));
    ctx.window.history.back();
    await settle(ctx);
    assert.deepEqual(shown(ctx), ["recent"]);
    assert.equal(topTitle(ctx), "Lantern walk", "what was drawn is there while it is read again");
    assert.equal(cards(ctx).length, 11);
    release();
    await settle(ctx);
    assert.equal(asked(ctx).length, 2);
    assert.equal(cards(ctx).length, 11);
  });

  test("Slideshow shows the folder's photos large; Share opens the picture of it; leaving the screen puts both away", async (t) => {
    const ctx = await phone(t);
    await press(ctx, tab(ctx, "recent"));
    const slideshow = () => ctx.document.querySelector(".slideshow.active");

    await press(ctx, el(ctx, "recent-top").querySelector(".recent-actions button"));
    assert.ok(slideshow(), "the slideshow over the screen");
    assert.ok(ctx.server.urls().some((u) => /\/api\/library\/ids\?kind=folder&folder=D%3A%5CPictures%5C2026-12-09%20-%20Lantern%20walk&recursive=0&media=photo/.test(u)));
    assert.deepEqual(shown(ctx), ["recent"], "no screen opened under it");

    await press(ctx, tab(ctx, "today"));
    assert.ok(!slideshow(), "another screen puts it away");

    await press(ctx, tab(ctx, "recent"));
    const share = [...cards(ctx)[0].querySelectorAll(".recent-actions button")].find((b) => b.textContent === "Share");
    await press(ctx, share);
    const exported = pageExports(ctx.window, "web/common/today-export.js");
    assert.ok(exported.exportIsOpen(), "the folder shared as a picture");
    await press(ctx, tab(ctx, "browse"));
    assert.ok(!exported.exportIsOpen());
  });

  test("a chip narrows the folders, Show more asks the next of them, the chip again shows them all", async (t) => {
    const ctx = await phone(t);
    await press(ctx, tab(ctx, "recent"));

    await press(ctx, chips(ctx)[0]);
    assert.equal(JSON.parse(asked(ctx).at(-1).get("among")).value, "People/Wren Halloway");
    assert.equal(asked(ctx).at(-1).get("offset"), "0");
    assert.equal(topTitle(ctx), "Lantern walk");
    assert.equal(names(ctx)[0], "Trail 1", "the regatta and the puddles hold no photo of Wren");
    assert.equal(cards(ctx).length, 11);
    assert.equal(chips(ctx)[0].getAttribute("aria-pressed"), "true", "the chip pressed, the cloud kept");
    assert.equal(chips(ctx).length, 2);
    assert.match(el(ctx, "recent-all").textContent, /Only Wren Halloway · Show all/);

    await press(ctx, el(ctx, "recent-more"));
    assert.equal(JSON.parse(asked(ctx).at(-1).get("among")).value, "People/Wren Halloway", "the next of the narrowed folders");
    assert.equal(asked(ctx).at(-1).get("offset"), "12");
    assert.equal(cards(ctx).length, 13, "Wren's last two appended");
    assert.ok(hidden(ctx, "recent-more"), "fourteen of Wren's folders: no more");

    await press(ctx, chips(ctx)[0]);
    assert.equal(asked(ctx).at(-1).get("among"), null);
    assert.equal(asked(ctx).at(-1).get("limit"), "12", "all of them again from the top");
    assert.equal(cards(ctx).length, 11);
    assert.equal(names(ctx)[0], "Autumn regatta");

    await press(ctx, el(ctx, "recent-more"));
    assert.deepEqual([asked(ctx).at(-1).get("offset"), asked(ctx).at(-1).get("limit")], ["12", "12"]);
    assert.equal(cards(ctx).length, 15, "the last four appended");
    assert.equal(names(ctx).at(-1), "Trail 13");
    assert.ok(hidden(ctx, "recent-more"), "nothing after them");

    await press(ctx, chips(ctx)[1]);
    assert.equal(cards(ctx).length, 0);
    assert.equal(el(ctx, "recent-top").querySelector(".recent-top-title"), null);
    assert.match(el(ctx, "recent-said").textContent, /No folder of these holds a photo with Coast/);
    assert.equal(chips(ctx).length, 2, "the cloud kept");
    await press(ctx, el(ctx, "recent-all"));
    assert.equal(topTitle(ctx), "Lantern walk");
  });

  test("a read that fails says so with Try again; a Show more that fails keeps the cards and is offered again", async (t) => {
    let failing = true;
    const ctx = await phone(t, (url) => (failing ? answer(500, { error: "The library is locked" }) : recentReply(url)));
    await press(ctx, tab(ctx, "recent"));

    assert.ok(!hidden(ctx, "recent-retry"), "Try again");
    assert.match(el(ctx, "recent-said").textContent, /\S/);
    assert.ok(el(ctx, "recent-said").classList.contains("problem-text"));
    failing = false;
    await press(ctx, el(ctx, "recent-retry"));
    assert.ok(hidden(ctx, "recent-retry"));
    assert.equal(cards(ctx).length, 11);

    failing = true;
    await press(ctx, el(ctx, "recent-more"));
    assert.equal(cards(ctx).length, 11, "the cards drawn stay");
    assert.ok(hidden(ctx, "recent-retry"), "Show more is the way to try again");
    assert.ok(!hidden(ctx, "recent-more"));
    failing = false;
    await press(ctx, el(ctx, "recent-more"));
    assert.equal(cards(ctx).length, 15);
    assert.equal(el(ctx, "recent-said").textContent, "");
  });

  test("a slow reply landing after a chip was pressed is not drawn", async (t) => {
    const held = [];
    const ctx = await phone(t, (url) => new Promise((resolve) => held.push(() => resolve(recentReply(url)))));
    click(ctx.window, tab(ctx, "recent"));
    await settle(ctx);
    held.shift()();
    await settle(ctx);

    click(ctx.window, chips(ctx)[1]);    // Coast: no folder
    await settle(ctx);
    click(ctx.window, el(ctx, "recent-all"));    // and all again before it answered
    await settle(ctx);
    held.pop()();
    await settle(ctx);
    held.pop()();                                // Coast's, last
    await settle(ctx);
    assert.equal(cards(ctx).length, 11, "the reply to the last ask stands");
    assert.equal(el(ctx, "recent-said").textContent, "");
  });

  test("a chip whose read fails leaves the folders drawn; Show more asks their next page, not the chip's, and the chip is not left pressed", async (t) => {
    let failing = false;
    const ctx = await phone(t, (url) => (failing && new URL(url, "http://localhost").searchParams.get("among")
      ? answer(500, { error: "The library is locked" }) : recentReply(url)));
    await press(ctx, tab(ctx, "recent"));

    failing = true;
    await press(ctx, chips(ctx)[0]);
    assert.equal(cards(ctx).length, 11, "the folders drawn stay");
    assert.equal(chips(ctx)[0].getAttribute("aria-pressed"), "false", "the list is not Wren's, so no chip says it is");
    assert.ok(hidden(ctx, "recent-all"));
    failing = false;
    await press(ctx, el(ctx, "recent-more"));
    assert.equal(asked(ctx).at(-1).get("among"), null, "the next page of the list drawn");
    assert.equal(asked(ctx).at(-1).get("offset"), "12");
    assert.equal(names(ctx).at(-1), "Trail 13");
    assert.equal(cards(ctx).length, 15);
  });

  test("a chip pressed while Show more is offered: Show more is not offered until the chip's folders are drawn, and nothing of the old list is joined to them", async (t) => {
    const held = [];
    const ctx = await phone(t, (url) => (new URL(url, "http://localhost").searchParams.get("among")
      ? new Promise((resolve) => held.push(() => resolve(recentReply(url)))) : recentReply(url)));
    await press(ctx, tab(ctx, "recent"));

    click(ctx.window, chips(ctx)[0]);
    await settle(ctx);
    assert.ok(hidden(ctx, "recent-more"), "the list it would page is on its way out");
    click(ctx.window, el(ctx, "recent-more"));
    await settle(ctx);
    held.shift()();
    await settle(ctx);
    assert.equal(names(ctx)[0], "Trail 1", "Wren's folders");
    assert.equal(cards(ctx).length, 11);
    assert.equal(asked(ctx).filter((q) => q.get("offset") !== "0").length, 0, "no page of the old list asked");
  });

  test("a failure is said above the cards, where the press was", async (t) => {
    const ctx = await phone(t);
    await press(ctx, tab(ctx, "recent"));
    const said = el(ctx, "recent-said");
    assert.ok(said.compareDocumentPosition(el(ctx, "recent-list")) & 4, "the line comes before the list");
    assert.ok(el(ctx, "recent-chips").compareDocumentPosition(said) & 4, "after the chips");
  });

  test("more than 96 folders drawn by Show more stay drawn when Back reads them afresh", async (t) => {
    const many = (url) => {
      const q = new URL(url, "http://localhost").searchParams;
      const limit = Number(q.get("limit"));
      const offset = Number(q.get("offset") || 0);
      const all = Array.from({ length: 130 }, (_, i) => folder(i, `Folder ${i}`, "2026:12:09 20:00:00", [pick(1000 + i)]));
      return { folders: all.slice(offset, offset + limit), people: [], more: all.length > offset + limit, offset, limit, cloud: null };
    };
    const ctx = await phone(t, many);
    await press(ctx, tab(ctx, "recent"));
    for (let i = 0; i < 8; i += 1) await press(ctx, el(ctx, "recent-more"));
    assert.equal(cards(ctx).length, 107, "108 folders, the first the top cover");

    await press(ctx, cards(ctx)[99].querySelector(".recent-card-cover"));
    ctx.window.history.back();
    await settle(ctx);
    assert.deepEqual(shown(ctx), ["recent"]);
    assert.equal(asked(ctx).at(-1).get("limit"), "96");
    assert.equal(cards(ctx).length, 107, "the fresh 96 do not replace them");
  });

  test("another library chosen while Recent is read is another page: the first library's reply draws over nothing", async (t) => {
    let release;
    const ctx = await phone(t, (url) => new Promise((resolve) => { release = () => resolve(recentReply(url)); }));
    await press(ctx, tab(ctx, "recent"));
    await press(ctx, pill(ctx));
    assert.deepEqual(shown(ctx), ["library"]);
    release();
    await settle(ctx);
    assert.deepEqual(shown(ctx), ["library"], "the list stays shown, the tabs' Recent not opened by its reply");

    const navigated = () => ctx.consoleErrors.some((e) => /navigation/i.test(e && e.message ? e.message : String(e)));
    const other = [...el(ctx, "library-list").querySelectorAll(".library-choice")].find((b) => b.textContent === "beta");
    await press(ctx, other);
    assert.ok(navigated(), "another library is another page, its Recent read afresh there");
    assert.equal(pageExports(ctx.window, "web/common/library.js").libraryAddress("beta"), "/beta/mobile.html");
  });
});
