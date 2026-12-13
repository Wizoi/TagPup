/**
 * Owner scenario (V38): the owner opens TagPup, which opens on Home -- Today -- and presses through dates and widths
 * (docs/plans/on-this-day.md, cuts 5a and 8, "How each cut fails"). Every reply is one the real route wrote
 * (fixtures/today_replies.json, tests/test_opening_today.py):
 *  - an address naming nothing opens Home, the rail's Home current and the sidebar put away; a reload on Home stays on
 *    it, the pill's other library opens on it too; a deep link (a folder, a view, a person's) opens its own page;
 *  - while the first reply is slow the page is usable: Browse leaves Home and the late reply draws nothing;
 *  - a card's grid opened from Home closes it, and Back returns to Home, Forward to the grid -- as a browser goes Back,
 *    with no hashchange between two addresses that differ in more than their hash; the rail's Home works after it;
 *  - Back, or the crumb "Back to On This Day" on what was opened from it, returns to Home as it was left (owner
 *    2026-12-11): its width, where it was scrolled to, the print shown large; the crumb goes as many places back as it
 *    takes, and is gone once Home is, or once a place is made after going Back past it;
 *  - the title is the window in words, never the library's span of years ("December 10", not "December 10, 1970 to 2025");
 *  - rapid date presses: each sends a request, and only the reply to the last is drawn, whichever lands last;
 *  - the library switched while a reply is out: the reply of the library left is dropped, never drawn over the new one;
 *  - a clip is a poster on its card with a play mark, never the stage's hero, and plays where it is on a tap;
 *  - a read that fails says so in a sentence (the server's own);
 *  - at an address naming no library (the remote door's root while the pill goes to one), Today waits quietly: no
 *    sentence, never that the server did not answer, and asks the server nothing.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { loadApp, FakeServer, flush, click, closeAllApps, REPO_ROOT, answer, pageExports } from "./harness.mjs";

const REPLIES = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "tests", "frontend", "fixtures", "today_replies.json"), "utf8"));

/** TagPup's page at `url` with /api/today held: each request waits until the test answers it (`out`, in the order sent). */
async function openPage(t, { reduceMotion = false, url, images = [] } = {}) {
  const out = [];
  const server = new FakeServer()
    .on("/api/databases", { databases: ["photo_index", "ridge-track"], selected: "photo_index" })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/scan", [])
    .on("/api/today/cloud", { items: [] })
    .on("/api/today", (url) => new Promise((resolve) => out.push({ url, resolve })));
  const ctx = await loadApp("tagpup", {
    t, server, url,
    before: (window) => {
      window.matchMedia = (query) => ({ matches: reduceMotion && query.includes("reduce") });
      const Made = window.Image;
      window.Image = function (...given) { const image = new Made(...given); images.push(image); return image; };
    },
  });
  await flush(ctx.window);
  return { ...ctx, out };
}

/** The reply `out[at]` answered as the fixture `name` (its status and body), and what it started settled. */
async function reply(ctx, at, name) {
  const { status, reply: body } = REPLIES[name];
  ctx.out[at].resolve(answer(status, JSON.parse(JSON.stringify(body))));
  await flush(ctx.window, 4);
}

function pressDate(ctx, value) {
  const input = ctx.document.getElementById("today-date");
  input.value = value;
  input.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
}

const wallYears = (document) => [...document.querySelectorAll("#today-wall .today-card")].map((card) => Number(card.dataset.year));
const said = (document) => document.getElementById("today-said").textContent;
const onHome = (ctx) => !ctx.document.getElementById("today-page").hidden;
const railCurrent = (ctx) => [...ctx.document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail);
const pressRail = async (ctx, id) => {
  click(ctx.window, ctx.document.querySelector(`.rail [data-rail="${id}"]`));
  await flush(ctx.window, 4);
};

afterEach(() => closeAllApps());

describe("Home, the page TagPup opens on", () => {
  test("an address naming nothing opens Home: the rail's Home current, the sidebar put away; a reload stays on it", async (t) => {
    const ctx = await openPage(t);
    assert.ok(onHome(ctx), "the page did not open on Home");
    assert.equal(ctx.window.location.hash, "#today", "the address does not say Home, so a reload would leave it");
    assert.deepEqual(railCurrent(ctx), ["home"]);
    assert.ok(ctx.document.body.classList.contains("today-open"), "the sidebar and the grid are not put away");
    assert.equal(ctx.out.length, 1, "Today asked once");
    assert.equal(ctx.document.getElementById("today-close"), null, "Browse is the way out, not a button of its own");
    const { libraryAddress } = pageExports(ctx.window, "web/common/library.js");
    assert.equal(libraryAddress("ridge-track"), "/ridge-track/#today", "the pill's other library opens on Home too");
    const reloaded = await openPage(t, { url: ctx.window.location.href });
    assert.ok(onHome(reloaded), "a reload left Home");
    assert.deepEqual(railCurrent(reloaded), ["home"]);
  });

  for (const [what, search] of [["a folder", "?path=D%3A%2FPhotos%2F2019"], ["a view", "?view=all"],
    ["a person's", "?view=person&value=People%2FWren%20Halloway"]]) {
    test(`a deep link to ${what} opens its own page, never Home`, async (t) => {
      const ctx = await openPage(t, { url: `http://localhost:8090/photo_index/${search}` });
      assert.equal(onHome(ctx), false, "Home opened over a deep link");
      assert.equal(ctx.out.length, 0, "Today was asked");
      assert.equal(ctx.window.location.hash, "");
      assert.deepEqual(railCurrent(ctx), ["browse"]);
    });
  }

  test("Browse from a Home with nothing under it opens every photo, newest first, in Home's place", async (t) => {
    const ctx = await openPage(t);
    await reply(ctx, 0, "day");
    assert.equal(ctx.document.title, "TagPup - Home", "the tab named the page by its old tagline");
    const steps = ctx.window.history.length;
    await pressRail(ctx, "browse");
    await flush(ctx.window, 6);
    assert.equal(onHome(ctx), false);
    assert.match(ctx.window.location.search, /^\?view=all\b/, "Browse showed No Folder Open, an empty pane");
    assert.notEqual(ctx.document.title, "TagPup - Home", "Home's title stayed on the grid's tab");
    assert.equal(ctx.window.history.length, steps, "the whole library took Home's place, not a step of its own");
    assert.deepEqual(railCurrent(ctx), ["browse"]);
    assert.equal(ctx.document.getElementById("nav-all-photos").getAttribute("aria-current"), "true", "All photos lit");
  });

  test("while the first reply is slow the page is usable: Browse leaves Home, and the late reply draws nothing", async (t) => {
    const ctx = await openPage(t);
    assert.equal(ctx.document.getElementById("today-page").getAttribute("aria-busy"), "true");
    await pressRail(ctx, "browse");
    assert.equal(onHome(ctx), false);
    assert.equal(ctx.window.location.hash, "");
    assert.deepEqual(railCurrent(ctx), ["browse"]);
    await reply(ctx, 0, "day");
    assert.equal(onHome(ctx), false, "the late reply opened Home again");
    assert.deepEqual(wallYears(ctx.document), [], "the late reply was drawn");
    await pressRail(ctx, "home");
    assert.ok(onHome(ctx));
    assert.equal(ctx.out.length, 2, "Home asked again");
  });

  test("a card's grid opened from Home closes it; Back returns to Home, Forward to the grid", async (t) => {
    const ctx = await openPage(t);
    await reply(ctx, 0, "day");
    // A browser fires no hashchange for Back or Forward between addresses that differ in more than their hash (the
    // grid's `?view=` and Home's `#today`): only popstate. jsdom fires both, so its own is held back here, as Chrome's is.
    ctx.window.addEventListener("hashchange", (event) => { if (event.isTrusted) event.stopImmediatePropagation(); }, true);
    const steps = ctx.window.history.length;
    click(ctx.window, ctx.document.querySelector("#today-wall .today-see-all"));
    await flush(ctx.window, 4);
    assert.equal(onHome(ctx), false, "Home stayed over the grid");
    assert.match(ctx.window.location.search, /^\?view=day&/);
    assert.equal(ctx.window.location.hash, "", "the grid's address says Home: a reload would open Home over it");
    assert.equal(ctx.window.history.length, steps + 1, "the grid is a place of its own");
    assert.deepEqual(railCurrent(ctx), ["browse"]);
    ctx.window.history.back();
    await flush(ctx.window, 6);
    assert.ok(onHome(ctx), "Back from the grid did not return to Home");
    assert.equal(ctx.window.location.hash, "#today");
    assert.deepEqual(railCurrent(ctx), ["home"]);
    ctx.window.history.forward();
    await flush(ctx.window, 6);
    assert.equal(onHome(ctx), false, "Forward to the grid left Home over it");
    assert.match(ctx.window.location.search, /^\?view=day&/);
    ctx.window.history.back();
    await flush(ctx.window, 6);
    ctx.window.history.forward();
    await flush(ctx.window, 6);
    await pressRail(ctx, "home");
    assert.ok(onHome(ctx), "the rail's Home did nothing after Back and Forward");
  });
});

describe("coming back to Home as it was left", () => {
  /** Today's page scrolls as a browser's does: jsdom lays nothing out, so its scrollTop is a value the test sets. */
  const scrollable = (ctx) => {
    const page = ctx.document.getElementById("today-page");
    Object.defineProperty(page, "scrollTop", { value: 0, writable: true, configurable: true });
    return page;
  };
  const crumbs = (ctx) => [...ctx.document.querySelectorAll(".back-to-today")];
  const crumbShown = (ctx) => !ctx.document.querySelector("#folder-view-top .back-to-today").hidden;
  const pressed = (ctx) => ctx.document.querySelector('#today-page [data-scope][aria-pressed="true"]').dataset.scope;
  const holdBrowserHashchange = (ctx) => ctx.window.addEventListener("hashchange", (event) => {
    if (event.isTrusted) event.stopImmediatePropagation();
  }, true);

  test("Back from a card's grid: Home on the width pressed, scrolled where it was; the crumb shown only off Home", async (t) => {
    const ctx = await openPage(t);
    const page = scrollable(ctx);
    await reply(ctx, 0, "day");
    assert.equal(crumbs(ctx).length, 2, "a crumb on the grid and one on the photo open over it");
    assert.ok(crumbs(ctx).every((crumb) => crumb.hidden), "a crumb on Home itself");
    click(ctx.window, ctx.document.querySelector('#today-page [data-scope="week"]'));
    await reply(ctx, 1, "month");
    page.scrollTop = 420;
    holdBrowserHashchange(ctx);
    click(ctx.window, ctx.document.querySelector("#today-wall .today-see-all"));
    await flush(ctx.window, 4);
    assert.equal(onHome(ctx), false);
    assert.ok(crumbShown(ctx), "no way back to On This Day on the grid opened from it");
    page.scrollTop = 0;   // a hidden page forgets where it was scrolled to
    ctx.window.history.back();
    await flush(ctx.window, 6);
    assert.ok(onHome(ctx), "Back did not return to Home");
    assert.equal(pressed(ctx), "week", "Home came back on another width");
    assert.equal(page.scrollTop, 420, "Home came back at the top, not where it was left");
    assert.match(ctx.out.at(-1).url, /scope=week$/);
    await reply(ctx, ctx.out.length - 1, "month");
    assert.equal(page.scrollTop, 420, "the reply drawn on the return moved it");
    assert.equal(crumbShown(ctx), false, "the crumb stayed on Home");
    ctx.window.history.forward();
    await flush(ctx.window, 6);
    assert.ok(crumbShown(ctx), "Forward onto the grid lost the crumb");
    click(ctx.window, ctx.document.querySelector("#folder-view-top .back-to-today"));
    await flush(ctx.window, 6);
    assert.ok(onHome(ctx), "the crumb did not return to Home");
    assert.equal(pressed(ctx), "week");
  });

  test("the crumb goes back past every place opened after Home, to the print shown large as it was left", async (t) => {
    const ctx = await openPage(t);
    await reply(ctx, 0, "day");
    holdBrowserHashchange(ctx);
    ctx.server.on("/api/library/ids", { source: {}, total: 1, ids: [1], videos: [], complete: true })
      .on("/api/library/cards", { cards: [] });
    click(ctx.window, ctx.document.querySelector('#today-wall .today-print[data-id="1"] .today-pic'));
    click(ctx.window, ctx.document.getElementById("today-lb-folder"));
    await flush(ctx.window, 8);
    assert.equal(onHome(ctx), false);
    const { openLibraryView } = pageExports(ctx.window, "web/tagpup/library-view.js");
    openLibraryView({ kind: "all", value: null, recursive: false });   // and on, to the whole library, from the folder
    await flush(ctx.window, 8);
    assert.match(ctx.window.location.search, /^\?view=all/);
    assert.ok(crumbShown(ctx), "the crumb left with the second place opened from Home");
    click(ctx.window, ctx.document.querySelector("#folder-view-top .back-to-today"));
    await flush(ctx.window, 8);
    assert.ok(onHome(ctx), "the crumb did not go back the two places to Home");
    await reply(ctx, ctx.out.length - 1, "day");
    assert.ok(ctx.document.getElementById("today-lightbox").classList.contains("active"), "the print shown large is not shown again");
    assert.match(ctx.document.getElementById("today-lb-folder").textContent, /2019/);
  });

  test("a place made after going Back past Home has no crumb to it", async (t) => {
    const ctx = await openPage(t);
    await reply(ctx, 0, "day");
    holdBrowserHashchange(ctx);
    click(ctx.window, ctx.document.querySelector("#today-wall .today-see-all"));
    await flush(ctx.window, 4);
    await pressRail(ctx, "home");      // Home again, over the grid, in the grid's own place
    await pressRail(ctx, "browse");    // and closed there: that place no longer shows Home
    assert.equal(crumbShown(ctx), true, "the place Home was first left from is still behind");
    ctx.window.history.back();
    await flush(ctx.window, 6);
    assert.ok(onHome(ctx));
    await pressRail(ctx, "browse");    // Home closed in the place it was left from
    const { openLibraryView } = pageExports(ctx.window, "web/tagpup/library-view.js");
    openLibraryView({ kind: "all", value: null, recursive: false });
    await flush(ctx.window, 6);
    assert.equal(crumbShown(ctx), false, "a crumb to a place that no longer shows Home");
  });
});

describe("leaving Home for the whole library while that view is already open", () => {
  for (const [how, press] of [
    ["the pill of a library with no dated photo", (ctx) => click(ctx.window, ctx.document.querySelector("#today-said .today-pill"))],
    ["the Folders tab's All photos", (ctx) => click(ctx.window, ctx.document.getElementById("nav-all-photos"))],
  ]) {
    test(`${how} closes Home over the open view, where the view itself would not move`, async (t) => {
      const ctx = await openPage(t);
      await reply(ctx, 0, "nothing");
      pageExports(ctx.window, "web/tagpup/library-view.js").browseWholeLibrary();
      await flush(ctx.window, 6);
      await pressRail(ctx, "home");
      assert.ok(onHome(ctx), "Home is shown over the open view");
      await reply(ctx, 1, "nothing");
      press(ctx);
      await flush(ctx.window, 6);
      assert.equal(onHome(ctx), false, "Home closed, the view under it shown");
      assert.equal(ctx.window.location.hash, "");
    });
  }
});

describe("opening Today and pressing through it", () => {
  test("opens on the device's date and draws the year's card, the hero on the stage", async (t) => {
    const ctx = await openPage(t);
    const { document } = ctx;
    assert.equal(document.getElementById("today-page").hidden, false);
    assert.ok(document.body.classList.contains("today-open"), "the Library is put away under Today");
    assert.equal(ctx.out.length, 1);
    assert.match(ctx.out[0].url, /^\/photo_index\/api\/today\?md=\d{2}-\d{2}&year=\d{4}&scope=day$/);
    await reply(ctx, 0, "day");
    assert.deepEqual(wallYears(document), [2019]);
    assert.equal(document.getElementById("today-ago").textContent, "7 years ago");
    const { deviceDate, monthDaySaid } = pageExports(ctx.window, "web/tagpup/format.js");
    assert.equal(document.getElementById("today-title").textContent, monthDaySaid(deviceDate().slice(5)),
      "the title names the library's span of years, which every card already says its own of");
    assert.equal(document.getElementById("today-now").hidden, true, "Today is not offered on today");
  });

  test("the stage's large copy of the picture on show is asked at a high priority", async (t) => {
    const images = [];
    const ctx = await openPage(t, { images });
    await reply(ctx, 0, "day");
    const large = images.filter((image) => /photo-file/.test(image.getAttribute("src") || ""));
    assert.ok(large.length >= 1, "the 1,600 px copy was asked");
    assert.ok(large.every((image) => image.fetchPriority === "high"), "ahead of the thumbnails and the wall's");
  });

  test("rapid date presses draw only the reply to the last, whichever lands last", async (t) => {
    const ctx = await openPage(t);
    const { document } = ctx;
    pressDate(ctx, "2026-06-14");
    await flush(ctx.window);
    pressDate(ctx, "2026-06-16");
    await flush(ctx.window);
    assert.equal(ctx.out.length, 3, "a request a press");
    assert.match(ctx.out[2].url, /md=06-16&year=2026&scope=day$/);
    await reply(ctx, 2, "fallback");   // the last press's answer lands first
    await reply(ctx, 1, "day");        // then the earlier press's
    await reply(ctx, 0, "day");        // then the opening's
    assert.deepEqual(wallYears(document), [2021], "the last press's card, not an earlier one drawn over it");
    assert.equal(said(document), REPLIES.fallback.reply.fallback.reason, "the fallback's line, with its reason");
    assert.equal(document.getElementById("today-now").hidden, false, "Today offered on another date");
  });

  test("a library switched while the reply is out drops the reply of the library left", async (t) => {
    const ctx = await openPage(t);
    const { document, window } = ctx;
    window.history.pushState({}, "", "/ridge-track/");
    await reply(ctx, 0, "day");
    assert.deepEqual(wallYears(document), [], "photo_index's cards are not drawn on ridge-track");
    assert.equal(document.querySelectorAll("#today-slides .today-slide").length, 0);
    click(window, document.querySelector('#today-page [data-scope="week"]'));
    await flush(window);
    assert.match(ctx.out[1].url, /^\/ridge-track\/api\/today\?.*&scope=week$/, "the next ask is the library now open's");
    await reply(ctx, 1, "fallback");
    assert.deepEqual(wallYears(document), [2021]);
  });

  test("a clip is a poster on its card, never the hero, and plays where it is on a tap", async (t) => {
    const ctx = await openPage(t);
    const { document, window } = ctx;
    await reply(ctx, 0, "day");
    const stage = [...document.querySelectorAll("#today-slides .today-slide")];
    assert.deepEqual(stage.map((slide) => Number(slide.dataset.id)), [1], "the photo alone on the stage");
    assert.match(stage[0].querySelector("img").getAttribute("src"), /^\/photo_index\/api\/photo-thumb\?id=1&/,
      "the thumbnail first, the large copy once it has loaded");
    const clip = document.querySelector('#today-wall .today-print[data-kind="video"]');
    assert.ok(clip.classList.contains("is-clip"));
    assert.match(clip.querySelector("img").getAttribute("src"), /^\/photo_index\/api\/photo-thumb\?id=2&/, "its poster");
    assert.equal(clip.querySelector("video"), null, "nothing plays until it is tapped");
    click(window, clip.querySelector(".today-play"));
    const video = clip.querySelector("video");
    assert.match(video.getAttribute("src"), /^\/photo_index\/api\/video-file\?id=2&/);
    assert.ok(video.hasAttribute("controls"));
  });

  test("a read that fails says why in a sentence, and draws no card", async (t) => {
    const ctx = await openPage(t);
    const { document } = ctx;
    await reply(ctx, 0, "refused");
    assert.equal(said(document), REPLIES.refused.reply.error);
    assert.ok(document.getElementById("today-said").classList.contains("problem"));
    assert.deepEqual(wallYears(document), []);
  });

  test("at an address naming no library Today waits quietly, never saying the server did not answer", async (t) => {
    const ctx = await openPage(t, { url: "http://localhost:8090/#today" });
    assert.equal(said(ctx.document), "");
    assert.equal(ctx.document.getElementById("today-page").getAttribute("aria-busy"), "true", "not a loading state");
    assert.equal(ctx.out.length, 0, "Today was asked of the server with no library");
  });

  test("Calm under reduced motion: no tilt, the hero holds still", async (t) => {
    const ctx = await openPage(t, { reduceMotion: true });
    const page = ctx.document.getElementById("today-page");
    assert.ok(page.classList.contains("calm"));
    assert.equal(page.style.getPropertyValue("--today-tilt-on"), "0");
    assert.equal(page.style.getPropertyValue("--today-kb-to"), page.style.getPropertyValue("--today-kb-from"));
  });
});
