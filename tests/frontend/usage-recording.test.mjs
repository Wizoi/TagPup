/**
 * What family look at, counted by the page (Integration, I30; web/common/usage.js): a card half on screen for a second
 * is seen once a page load, a card scrolled past is not; a photo opened counts its time, not while the tab is hidden;
 * one batch goes as the page goes; nothing leaves the page at this PC's own door. A fake observer and clock: no wait.
 *
 * And the pages that show photos besides the grid and the viewer (docs/plans/usage-statistics-and-edit-audit.md, cut 3),
 * as a relative signed in at the remote door uses them: Recent's wall pictures and its stage's covers seen, each frame
 * of a slideshow the person started opened, frames turning in a hidden tab counting nothing; On This Day's prints and
 * its stage's heroes seen, a print shown large opened and closed with its lightbox. A stage left turning and drawn
 * again opens nothing: opened is the person's act (the main session, 2026-12-12). The phone's Today tiles seen and its
 * story's pick opened until Back. Fictional names only.
 */
import fs from "node:fs";
import path from "node:path";
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { makeUsage, SEEN_AFTER_MS } from "../../web/common/usage.js";
import { SLIDE_MS } from "../../web/common/today-treatment.js";
import { WAIT_MS } from "../../web/common/slideshow.js";
import { loadApp, FakeServer, flush, click, closeAllApps, testClock, advance, intersect, answer, REPO_ROOT } from "./harness.mjs";
import { PHONE_PAGE, el, settle } from "./phone-page.mjs";

function scene({ signedIn = true } = {}) {
  const sent = [];
  const listeners = {};
  let clock = 0;
  let timers = [];
  const target = (name) => ({ addEventListener: (kind, fn) => { listeners[`${name}:${kind}`] = fn; } });
  const doc = { ...target("doc"), hidden: false };
  let observer = null;
  class Observer {
    constructor(fn) { this.fn = fn; this.watched = new Set(); observer = this; }
    observe(card) { this.watched.add(card); }
    unobserve(card) { this.watched.delete(card); }
  }
  const usage = makeUsage({
    win: target("win"), doc, Observer, send: (body) => { sent.push(body); }, signedIn: () => signedIn,
    now: () => clock,
    later: (fn, ms) => { const t = { at: clock + ms, fn }; timers.push(t); return t; },
    cancel: (t) => { timers = timers.filter((each) => each !== t); },
    every: () => {},
  });
  return {
    usage, sent, doc,
    get observer() { return observer; },
    pass(ms) {
      clock += ms;
      const due = timers.filter((t) => t.at <= clock);
      timers = timers.filter((t) => t.at > clock);
      due.forEach((t) => t.fn());
    },
    show(card, on) { observer.fn([{ target: card, isIntersecting: on, intersectionRatio: on ? 0.6 : 0 }]); },
    fire(name) { listeners[name](); },
    timersOut: () => timers.length,
  };
}

const card = () => ({ isConnected: true });

describe("a card is seen after a second in view", () => {
  test("a card in view a second is seen once a page load; one scrolled past is not", () => {
    const s = scene();
    const [stays, flies, back] = [card(), card(), card()];
    s.usage.watch(stays, 11);
    s.usage.watch(flies, 12);
    s.usage.watch(back, 11);
    s.show(stays, true);
    s.show(flies, true);
    s.pass(SEEN_AFTER_MS / 2);
    s.show(flies, false);                       // a fly-by: its timer cleared, nothing counted
    assert.equal(s.timersOut(), 1);
    s.pass(SEEN_AFTER_MS);
    s.show(back, true);                         // the same photo again, scrolled back to: already seen
    s.pass(SEEN_AFTER_MS * 2);
    s.fire("win:pagehide");
    assert.deepEqual(s.sent, [{ seen: [11], opened: [] }]);
  });

  test("a photo opened is sent as the tab is hidden, its hidden time not counted, and its time going on when shown, not a second view", () => {
    const s = scene();
    s.usage.opened(21);
    s.pass(4000);
    s.doc.hidden = true;
    s.fire("doc:visibilitychange");             // hidden: the open view is closed into a batch and sent
    s.pass(60000);
    s.doc.hidden = false;
    s.fire("doc:visibilitychange");
    s.pass(1000);
    s.fire("win:pagehide");
    assert.deepEqual(s.sent.map((batch) => batch.opened), [[[21, 4000]], [[21, 1000, 0]]]);
  });

  test("a card removed from the page is let go at the next send", () => {
    const s = scene();
    const gone = card();
    s.usage.watch(gone, 31);
    gone.isConnected = false;
    s.fire("win:pagehide");
    assert.equal(s.observer.watched.size, 0);
  });
});

describe("a photo shown while the tab is hidden", () => {
  test("a slideshow turning in a hidden tab counts nothing; the frame on show when the tab is shown is one open", () => {
    const s = scene();
    s.usage.opened(51);
    s.pass(2000);
    s.doc.hidden = true;
    s.fire("doc:visibilitychange");             // 51's view closed into a batch and sent
    [52, 53, 54].forEach((id) => { s.usage.opened(id); s.pass(7000); });
    s.doc.hidden = false;
    s.fire("doc:visibilitychange");             // 54 is on show: opened now, a fresh view
    s.pass(3000);
    s.usage.closed();
    s.fire("win:pagehide");
    assert.deepEqual(s.sent.map((batch) => batch.opened), [[[51, 2000]], [[54, 3000]]]);
  });

  test("a view closed by its photo's id closes only that one: the phone's story put away after another opened", () => {
    const s = scene();
    s.usage.opened(61);                         // the story's pick
    s.pass(1000);
    s.usage.opened(62);                         // a print shown large over it
    s.pass(4000);
    s.usage.closed(61);                         // the story put away: not the other view
    s.pass(1000);
    s.usage.closed(62);
    s.fire("win:pagehide");
    assert.deepEqual(s.sent.map((batch) => batch.opened), [[[61, 1000], [62, 5000]]]);
  });
});

describe("this PC is not counted", () => {
  test("at this PC's own door nothing is sent", () => {
    const s = scene({ signedIn: false });
    const one = card();
    s.usage.watch(one, 41);
    s.show(one, true);
    s.pass(SEEN_AFTER_MS);
    s.usage.opened(41);
    s.fire("win:pagehide");
    assert.deepEqual(s.sent, []);
  });
});

/** A relative signed in at the remote door: their page reports (whoIsSignedIn, web/common/me.js). */
const RELATIVE = { success: true, this_pc: false, role: "viewer", can: ["view"], display_name: "Tern Holloway" };

/** The ids every report of the page named, seen and opened, in the order sent. */
function reported(server) {
  const bodies = server.calls.filter((call) => call.method === "POST" && /\/api\/usage$/.test(call.url)).map((call) => call.body);
  return { seen: bodies.flatMap((body) => body.seen), opened: bodies.flatMap((body) => body.opened.map((view) => view[0])) };
}

function hideTab(window, hidden) {
  Object.defineProperty(window.document, "hidden", { configurable: true, get: () => hidden });
  window.document.dispatchEvent(new window.Event("visibilitychange"));
}

const goes = async (window) => {
  window.dispatchEvent(new window.Event("pagehide"));
  await flush(window);
};

describe("the pages besides the grid count what they show", () => {
  beforeEach((t) => testClock(t));
  afterEach(() => closeAllApps());

  const pick = (id, kind = "photo") => ({ id, kind, path: `D:\\Pictures\\x\\${id}.jpg`, taken: "2026:12:09 20:00:00",
    thumb: `/api/photo-thumb?id=${id}&v=1`, width: 800, height: 600, mtime: 1, faces: 0, focus: null, people: [] });
  const folder = (name, newest, picks) => ({ path: `D:\\Pictures\\${name}`, name, title: name, count: picks.length,
    newest, oldest: newest, picks, more: 0 });
  const FOLDERS = [
    folder("Lantern walk", "2026:12:09 20:27:46", [pick(41), pick(40)]),
    folder("Autumn regatta", "2026:12:02 11:00:00", [pick(7)]),
    folder("Puddles", "2026:11:30 09:00:00", [pick(5, "video")]),
    folder("Kite day", "2026:11:22 10:00:00", [pick(3), pick(2)]),
    folder("Ridge hike", "2019:07:04 12:00:00", [pick(1)]),
  ];
  const card = (id) => ({ id, thumb: `/api/photo-thumb?id=${id}&v=1`, path: `D:\\Pictures\\x\\${id}.jpg`, mtime: 1, media: "photo" });

  test("Recent: the wall's pictures and the turning stage's covers seen, each slideshow frame opened, a hidden tab's frames not", async (t) => {
    const server = new FakeServer()
      .on("/api/me", RELATIVE)
      .on("/api/databases", { databases: ["birch-lane"] })
      .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
      .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
      .on("/api/library/recent-folders", { folders: FOLDERS, people: [], more: false, offset: 0, limit: 24, cloud: null })
      .on("/api/library/ids", { ids: [3, 2], total: 2, videos: [] })
      .on("/api/library/cards", { cards: [card(3), card(2)] });
    const ctx = await loadApp("tagpup", { t, url: "http://localhost:8090/birch-lane/#recent", server,
      before: (window) => window.localStorage.setItem("tagpup.library", "birch-lane") });
    await flush(ctx.window, 8);
    const { window, document } = ctx;
    const pictures = [...document.querySelectorAll("#recent-list .recent-card img")];
    await intersect(window, pictures);
    await advance(window, SEEN_AFTER_MS);
    for (let turn = 0; turn < 7; turn++) await advance(window, SLIDE_MS);   // the stage left turning: 41, 7, a clip, ...
    click(window, document.querySelector('#recent-page [data-limit="48"]'));   // and drawn again
    await flush(window, 8);
    await advance(window, SLIDE_MS);
    assert.deepEqual(reported(server).opened, [], "a turning stage opened its covers");
    const kite = [...document.querySelectorAll("#recent-list .recent-card")].find((each) => each.dataset.path.endsWith("Kite day"));
    click(window, [...kite.querySelectorAll("button")].find((button) => button.textContent === "Slideshow"));
    await flush(window, 8);                    // frame 1: photo 3, over the stage
    // No copy loads here: each frame waits WAIT_MS past its time for the next one's copy, then shows it anyway.
    await advance(window, SLIDE_MS + WAIT_MS); // frame 2: photo 2; the stage turning behind it counts nothing
    await flush(window);
    hideTab(window, true);                     // 2's view closed and sent
    await advance(window, SLIDE_MS + WAIT_MS); // frame 3 (photo 3 again) drawn in the hidden tab
    await flush(window);
    assert.deepEqual(reported(server).opened, [3, 2], "a frame drawn in a hidden tab was counted");
    hideTab(window, false);                    // photo 3 on show: opened now
    click(window, document.querySelector(".slideshow-close"));
    await goes(window);
    const { seen, opened } = reported(server);
    assert.deepEqual(seen.sort((a, b) => a - b), [1, 2, 3, 7, 41], "the wall's pictures and the stage's covers, each once");
    assert.deepEqual(opened, [3, 2, 3]);
  });

  const REPLIES = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "tests", "frontend", "fixtures", "today_replies.json"), "utf8"));
  const fixture = (name) => answer(REPLIES[name].status, JSON.parse(JSON.stringify(REPLIES[name].reply)));

  test("On This Day: the turning stage's heroes and a print seen, the print shown large opened and closed with the lightbox", async (t) => {
    const server = new FakeServer()
      .on("/api/me", RELATIVE)
      .on("/api/databases", { databases: ["photo_index"], selected: "photo_index" })
      .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
      .on("/api/folder/scan", [])
      .on("/api/today/cloud", { items: [] })
      .on("/api/today", () => fixture("month"));
    const ctx = await loadApp("tagpup", { t, server, url: "http://localhost:8090/photo_index/" });
    await flush(ctx.window, 8);
    const { window, document } = ctx;
    for (let turn = 0; turn < 6; turn++) await advance(window, SLIDE_MS);   // the stage left turning: 1, 19, 13, 7, 1, ...
    click(window, document.querySelector('#today-page [data-scope="week"]'));   // and drawn again
    await flush(window, 8);
    await advance(window, SLIDE_MS);
    assert.deepEqual(reported(server).opened, [], "a turning stage opened its heroes");
    const print = document.querySelector('#today-wall .today-print[data-id="13"]');
    await intersect(window, [print]);
    await advance(window, SEEN_AFTER_MS);
    click(window, print.querySelector(".today-pic"));
    await flush(window);
    await advance(window, SLIDE_MS);           // the stage turns to its next year behind the lightbox
    click(window, document.getElementById("today-lb-close"));
    await goes(window);
    const { seen, opened } = reported(server);
    assert.deepEqual(seen.sort((a, b) => a - b), [1, 7, 13, 19], "each hero and the print, once a page load");
    assert.deepEqual(opened, [13], "the print shown large alone; the stage opened nothing");
  });

  test("the phone's Today: a tile seen, the story's pick opened until Back", async (t) => {
    const server = new FakeServer()
      .on("/api/me", RELATIVE)
      .on("/api/databases", { databases: ["alpha"] })
      .on("/api/today/cloud", () => fixture("cloud"))
      .on("/api/today", () => fixture("day"));
    const ctx = await loadApp("phone", { t, server, url: PHONE_PAGE });
    await settle(ctx);
    const tile = el(ctx, "today-years").querySelector(".today-tile");
    await intersect(ctx.window, [tile]);
    await advance(ctx.window, SEEN_AFTER_MS);
    click(ctx.window, tile);
    await settle(ctx);
    ctx.window.history.back();
    await settle(ctx);
    await goes(ctx.window);
    assert.deepEqual(reported(server), { seen: [1], opened: [1] });
  });
});
