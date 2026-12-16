/**
 * Owner scenario (V44): Recent, designed (docs/plans/recent-redesign.md, cut A; web/tagpup/recent-*.js). The owner opens
 * Recent from the rail after a day out: the newest folders on the stage, the rest a wall of cards, each opening its folder
 * in Browse (Back comes back to Recent), with Slideshow, Share and Open in Browse; "Last 12" asks 12 and is remembered, Show
 * more asks the next page; a cloud item narrows the folders, pressed again shows them all, a narrowing to nothing says
 * so. A slow read answered after a second ask is not drawn; a read that fails says so; a folder of clips alone offers no
 * slideshow. The stage's buttons take a click (owner 2026-12-16: today.css, linked after style.css, let every click
 * through to the photo). Native backslash paths; fictional names only.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { JSDOM } from "jsdom";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock, answer, advance, REPO_ROOT } from "./harness.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const LIBRARY = "birch-lane";
const URL_ = `http://localhost:8090/${LIBRARY}/`;

const pick = (id, kind = "photo") => ({ id, kind, path: `D:\\Pictures\\x\\${id}.jpg`, taken: "2026:12:09 20:00:00",
  thumb: `/api/photo-thumb?id=${id}&v=1`, width: 800, height: 600, mtime: 1, faces: 0, focus: null, people: [] });

function folder(n, name, newest, picks) {
  return { path: `D:\\Pictures\\${name}`, name, title: name.replace(/^\d{4}-\d{2}-\d{2} - /, ""), count: 10 + n,
    newest, oldest: newest, picks, more: 10 + n - picks.length };
}

const FOLDERS = [
  folder(0, "2026-12-09 - Lantern walk", "2026:12:09 20:27:46", [pick(41), pick(40), pick(39)]),
  folder(1, "Autumn regatta", "2026:12:02 11:00:00", [pick(7)]),
  folder(2, "2026-11-30 - Puddles", "2026:11:30 09:00:00", [pick(5, "video")]),
  folder(3, "2026-11-22 - Kite day", "2026:11:22 10:00:00", [pick(3), pick(2)]),
  folder(4, "2019 Ridge hike", "2019:07:04 12:00:00", [pick(1)]),
];
const CLOUD = { total: 30, items: [
  { kind: "person", person: "id:9", name: "Wren Halloway", tag: "People/Wren Halloway", count: 6, score: 4,
    source: { kind: "person", value: "People/Wren Halloway", recursive: false } },
  { kind: "tag", tag: "Trips/Coast", count: 3, score: 1, source: { kind: "keyword_only", value: "Trips/Coast", recursive: false } },
] };

/** The reply to `url` as the server would make it of FOLDERS: limit, offset, among (Wren's folders: the first and fourth). */
function recentReply(url) {
  const q = new URL(url, "http://localhost").searchParams;
  const limit = Number(q.get("limit") || 24);
  const offset = Number(q.get("offset") || 0);
  const among = q.get("among");
  const held = among ? (JSON.parse(among).value === "People/Wren Halloway" ? [FOLDERS[0], FOLDERS[3]] : []) : FOLDERS;
  return { folders: held.slice(offset, offset + limit), people: [], more: held.length > offset + limit, offset, limit,
    cloud: offset || among ? null : CLOUD };
}

async function open(t, { remembered = null } = {}) {
  const server = new FakeServer()
    .on("/api/databases", { databases: [LIBRARY] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/today", { years: [], fallback: null })
    .on("/api/library/recent-folders", (url) => recentReply(url))
    .on("/api/library/ids", { ids: [7], total: 1, videos: [] })
    .on("/api/library/cards", { cards: [{ id: 7, thumb: "/api/photo-thumb?id=7&v=1", mtime: 1, media: "photo" }] });
  const before = (window) => {
    window.localStorage.setItem("tagpup.library", LIBRARY);
    if (remembered) window.localStorage.setItem("tagpup.recent.limit", remembered);
  };
  const ctx = await loadApp("tagpup", { t, url: `${URL_}#recent`, server, before });
  await flush(ctx.window, 8);
  ctx.page = ctx.document.getElementById("recent-page");
  ctx.cards = () => [...ctx.page.querySelectorAll(".recent-card")];
  ctx.names = () => ctx.cards().map((card) => card.querySelector(".recent-name").textContent);
  ctx.asked = () => ctx.server.urls().filter((u) => u.includes("/api/library/recent-folders"))
    .map((u) => new URL(u, "http://localhost").searchParams);
  ctx.press = async (element) => { click(ctx.window, element); await flush(ctx.window, 8); };
  return ctx;
}

describe("Recent, designed", () => {
  test("the stage's buttons take a click: the page's stylesheets in the order it links them", () => {
    // The harness loads no stylesheet, so the cascade is asked here, of the two files that decide it.
    const web = path.join(REPO_ROOT, "web");
    const html = fs.readFileSync(path.join(web, "tagpup", "index.html"), "utf8");
    const sheets = [...html.matchAll(/<link rel="stylesheet" href="([^"]+)">/g)].map((m) => m[1])
      .filter((href) => href === "style.css" || href === "common/today.css");
    assert.deepEqual(sheets, ["style.css", "common/today.css"], "the order the cascade is asked in");
    const css = sheets.map((href) => fs.readFileSync(href === "style.css" ? path.join(web, "tagpup", href) : path.join(web, href), "utf8"));
    const dom = new JSDOM(`<style>${css.join("\n")}</style><div class="today-stage"><div class="today-words recent-words">`
      + `<div class="recent-stage-actions"><button>Open in Browse</button></div></div></div>`);
    assert.equal(dom.window.getComputedStyle(dom.window.document.querySelector("button")).pointerEvents, "auto",
      "every click on Slideshow, Share or Open in Browse landed on the photo under them");
  });

  test("the stage shows the newest folders and the wall the rest, each a card of its name, chip and count", async (t) => {
    const ctx = await open(t);
    assert.equal(ctx.page.hidden, false);
    assert.equal(ctx.window.location.hash, "#recent");
    const slides = [...ctx.page.querySelectorAll("#recent-slides .today-slide")];
    assert.deepEqual(slides.map((slide) => slide.dataset.path), FOLDERS.slice(0, 3).map((f) => f.path));
    assert.equal(ctx.document.getElementById("recent-title").textContent, "Lantern walk", "the stage's name keeps its date");
    assert.equal(slides[0].querySelectorAll(".recent-prints .today-print").length, 2, "the stage's collage is not the cover's next picks");
    assert.deepEqual(ctx.names(), ["Kite day", "2019 Ridge hike"]);
    assert.deepEqual(ctx.cards().map((card) => card.querySelector(".recent-count").textContent), ["13 photos", "14 photos"]);
    assert.ok(ctx.cards()[0].querySelector(".recent-cover img").getAttribute("src").startsWith(`/${LIBRARY}/api/photo-thumb?id=3`));
    assert.deepEqual([...ctx.cards()[0].querySelectorAll(".recent-actions button")].map((b) => b.textContent),
      ["Slideshow", "Share", "Open in Browse"]);
    const items = [...ctx.page.querySelectorAll("#recent-cloud .today-cloud-open")].map((b) => b.firstChild.textContent);
    assert.deepEqual(items, ["Wren Halloway", "Coast"]);
  });

  test("a folder of clips alone offers no slideshow; the stage's actions are its folder's; Share opens the export", async (t) => {
    const ctx = await open(t);
    const dots = [...ctx.document.querySelectorAll("#recent-dots button")];
    await ctx.press(dots[2]);
    const actions = [...ctx.document.querySelectorAll("#recent-stage-actions button")];
    assert.deepEqual(actions.map((b) => b.textContent), ["Share", "Open in Browse"], "a folder of clips alone offered a slideshow");
    await ctx.press(actions[0]);
    assert.ok(ctx.document.querySelector(".today-export"), "Share did not open the image export");
  });

  test("a card opens its folder in Browse by its native path, and Back comes back to Recent", async (t) => {
    const ctx = await open(t);
    await ctx.press(ctx.cards()[1]);
    assert.equal(ctx.page.hidden, true, "the grid opened under Recent");
    const asked = ctx.server.urls().filter((u) => u.includes("/api/library/ids")).map((u) => new URL(u, "http://localhost").searchParams);
    assert.deepEqual(asked.map((q) => [q.get("kind"), q.get("folder"), q.get("recursive")]), [["folder", "D:\\Pictures\\2019 Ridge hike", "0"]]);
    ctx.window.history.back();
    await flush(ctx.window, 8);
    assert.equal(ctx.window.location.hash, "#recent");
    assert.equal(ctx.page.hidden, false, "Back did not come back to Recent");
  });

  test("Last 12 asks twelve and is remembered; Show more asks the next page after those drawn", async (t) => {
    const ctx = await open(t, { remembered: "12" });
    assert.equal(ctx.asked().at(-1).get("limit"), "12", "the choice this browser remembered was not asked");
    await ctx.press(ctx.page.querySelector('[data-limit="96"]'));
    assert.equal(ctx.window.localStorage.getItem("tagpup.recent.limit"), "96");
    assert.equal(ctx.page.querySelector('[data-limit="96"]').getAttribute("aria-pressed"), "true");
    await ctx.press(ctx.page.querySelector('[data-limit="12"]'));
    ctx.server.first("/api/library/recent-folders", (url) => recentReply(url.replace("limit=12", "limit=4")));
    await ctx.press(ctx.page.querySelector('[data-limit="12"]'));
    const more = ctx.document.getElementById("recent-more");
    assert.equal(more.hidden, false, "Show more is not offered though a folder comes after");
    await ctx.press(more);
    const last = ctx.asked().at(-1);
    assert.deepEqual([last.get("limit"), last.get("offset")], ["12", "4"]);
    assert.deepEqual(ctx.names(), ["Kite day", "2019 Ridge hike"], "Show more's folder was not added after those drawn");
    assert.equal(more.hidden, true);
  });

  test("a cloud item narrows the folders, the stage too; pressed again shows them all; a narrowing to nothing says so", async (t) => {
    const ctx = await open(t);
    const item = () => ctx.page.querySelector("#recent-cloud .today-cloud-open");
    await ctx.press(item());
    assert.equal(JSON.parse(ctx.asked().at(-1).get("among")).value, "People/Wren Halloway");
    const slides = [...ctx.page.querySelectorAll("#recent-slides .today-slide")].map((slide) => slide.dataset.path);
    assert.deepEqual(slides, [FOLDERS[0].path, FOLDERS[3].path]);
    assert.equal(item().getAttribute("aria-pressed"), "true", "the cloud was not kept, or its item not pressed");
    await ctx.press(item());
    assert.equal(ctx.asked().at(-1).get("among"), null, "pressed again, the item still narrowed");
    assert.deepEqual(ctx.names(), ["Kite day", "2019 Ridge hike"]);
    await ctx.press(ctx.page.querySelectorAll("#recent-cloud .today-cloud-open")[1]);
    assert.equal(ctx.document.getElementById("recent-said").textContent, "No folder of these holds a photo with Coast.");
    assert.equal(ctx.page.querySelectorAll("#recent-cloud .today-cloud-open").length, 2, "the cloud went with the folders");
  });

  test("Slideshow shows the folder's photos large and closes on Escape", async (t) => {
    const ctx = await open(t);
    await ctx.press(ctx.cards()[1].querySelector(".recent-actions button"));
    const ids = ctx.server.urls().filter((u) => u.includes("/api/library/ids")).map((u) => new URL(u, "http://localhost").searchParams);
    assert.deepEqual(ids.map((q) => [q.get("folder"), q.get("media")]), [["D:\\Pictures\\2019 Ridge hike", "photo"]]);
    const box = ctx.document.querySelector(".slideshow");
    assert.ok(box.classList.contains("active"));
    assert.equal(box.querySelector(".slideshow-said").textContent, "2019 Ridge hike \u00b7 1 of 1");
    assert.equal(ctx.page.hidden, false, "the card under the action opened Browse too");
    ctx.document.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await flush(ctx.window, 4);
    assert.ok(!box.classList.contains("active"), "Escape did not close the slideshow");
  });

  test("only the last ask's reply is drawn: a slow first read answered after a second is not", async (t) => {
    const ctx = await open(t);
    let release;
    const slow = new Promise((resolve) => { release = resolve; });
    let asks = 0;
    ctx.server.first("/api/library/recent-folders", (url) => {
      asks += 1;
      return asks === 1 ? slow.then(() => ({ ...recentReply(url), folders: FOLDERS.slice(4) })) : recentReply(url);
    });
    await ctx.press(ctx.page.querySelector('[data-limit="48"]'));
    await ctx.press(ctx.page.querySelector('[data-limit="24"]'));
    release();
    await flush(ctx.window, 8);
    assert.deepEqual(ctx.names(), ["Kite day", "2019 Ridge hike"], "the first, slower reply was drawn over the last");
  });

  test("a failed Show more keeps the folders drawn, says so, and offers Show more again", async (t) => {
    const ctx = await open(t, { remembered: "12" });
    ctx.server.first("/api/library/recent-folders", (url) => recentReply(url.replace("limit=12", "limit=4")));
    await ctx.press(ctx.page.querySelector('[data-limit="12"]'));
    const more = ctx.document.getElementById("recent-more");
    ctx.server.first("/api/library/recent-folders", () => answer(500, { error: "The share did not answer." }));
    await ctx.press(more);
    assert.deepEqual(ctx.names(), ["Kite day"], "the failed Show more emptied the folders drawn");
    const said = ctx.document.getElementById("recent-said");
    assert.ok(said.classList.contains("problem"));
    assert.equal(said.textContent, "The share did not answer.");
    assert.equal(more.hidden, false, "Show more was not offered again");
  });

  test("Recent reopened shows every folder and a fresh cloud, not an earlier narrowing", async (t) => {
    const ctx = await open(t);
    await ctx.press(ctx.page.querySelector("#recent-cloud .today-cloud-open"));
    const stageActions = [...ctx.document.querySelectorAll("#recent-stage-actions button")];
    await ctx.press(stageActions.at(-1));
    assert.equal(ctx.page.hidden, true);
    ctx.window.history.back();
    await flush(ctx.window, 8);
    assert.equal(ctx.page.hidden, false);
    assert.equal(ctx.asked().at(-1).get("among"), null, "the reopened Recent kept its narrowing");
    assert.equal(ctx.page.querySelector("#recent-cloud .today-cloud-open").getAttribute("aria-pressed"), "false");
    assert.equal(ctx.document.getElementById("recent-cloud-all").hidden, true);
  });

  test("a Slideshow whose ids come after Recent closed does not open", async (t) => {
    const ctx = await open(t);
    let release;
    const slow = new Promise((resolve) => { release = resolve; });
    ctx.server.first("/api/library/ids", () => slow.then(() => ({ ids: [7], total: 1, videos: [] })));
    await ctx.press(ctx.cards()[1].querySelector(".recent-actions button"));
    await ctx.press(ctx.cards()[0]);
    assert.equal(ctx.page.hidden, true);
    release();
    await flush(ctx.window, 8);
    assert.ok(!ctx.document.querySelector(".slideshow.active"), "the slideshow opened over Browse");
  });

  test("Pause stops a show whose arrow was pressed before its cards came", async (t) => {
    const ctx = await open(t);
    let release;
    const slow = new Promise((resolve) => { release = resolve; });
    ctx.server.first("/api/library/ids", { ids: [7, 8], total: 2, videos: [] });
    ctx.server.first("/api/library/cards", () => slow.then(() => ({ cards: [] })));
    await ctx.press(ctx.cards()[1].querySelector(".recent-actions button"));
    await ctx.press(ctx.document.querySelector(".slideshow-next"));
    release();
    await flush(ctx.window, 8);
    await ctx.press(ctx.document.querySelector(".slideshow-pause"));
    await advance(ctx.window, 20000);
    assert.match(ctx.document.querySelector(".slideshow-said").textContent, /2 of 2$/, "the show stepped after Pause");
  });

  test("a failed read of a show's cards is asked again by the next step", async (t) => {
    const ctx = await open(t);
    ctx.server.first("/api/library/ids", { ids: [7, 8], total: 2, videos: [] });
    let reads_ = 0;
    ctx.server.first("/api/library/cards", () => (reads_++ ? { cards: [{ id: 8, thumb: "/api/photo-thumb?id=8&v=1", mtime: 1, media: "photo" }] }
      : answer(500, { error: "The share did not answer." })));
    await ctx.press(ctx.cards()[1].querySelector(".recent-actions button"));
    const reads = () => ctx.server.urls().filter((u) => u.includes("/api/library/cards")).length;
    const before = reads();
    await ctx.press(ctx.document.querySelector(".slideshow-next"));
    assert.equal(reads(), before + 1, "the step did not ask the failed batch again");
    assert.match(ctx.document.querySelector(".slideshow-said").textContent, /2 of 2$/);
  });

  test("a read that fails says so", async (t) => {
    const ctx = await open(t);
    ctx.server.first("/api/library/recent-folders", () => answer(409, { error: "This library's root has no location on this machine." }));
    await ctx.press(ctx.page.querySelector('[data-limit="12"]'));
    const said = ctx.document.getElementById("recent-said");
    assert.ok(said.classList.contains("problem"));
    assert.equal(said.textContent, "This library's root has no location on this machine.");
  });
});
