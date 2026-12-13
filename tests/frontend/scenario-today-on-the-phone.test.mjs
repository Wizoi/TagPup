/**
 * Owner scenario (V38): the owner opens TagPup on the phone and it opens on Today (web/tagpup/mobile-today.js,
 * docs/plans/on-this-day.md cut 6; DECISIONS 2026-12-07, THE PHONE OPENS ON TODAY). Every reply is one the real routes
 * wrote (fixtures/today_replies.json, tests/test_opening_today.py):
 *  - the page opens on Today: a tile a year, the window's words, the cloud of 15 under them; a chip narrows Today to its
 *    photos, as the desktop's cloud does (owner 2026-12-11): pressed, "Only X · Show all"; tapped again, Show all or
 *    another width shows them all; a narrowed reply that comes late is dropped; none left says so;
 *  - rapid taps through a story: one step for the story, a tap each pick, past the last back to the tiles;
 *  - a clip is its poster with a play mark, played on a tap, never a tile's cover beside a photo;
 *  - rapid presses of the width in the menu: only the reply to the last is drawn, whichever lands last;
 *  - another library chosen while Today is read: the page goes to it, the late reply moves no screen;
 *  - a read that fails says the server's sentence with Try again;
 *  - hide the photo shown from the menu: said with an Undo (an unhide), Today read again; the Hidden list lists it;
 *  - the tiles are sharp (DECISIONS 2026-12-08, PHONE TODAY'S TILES ARE SHARP): a thumbnail, then a copy sized for the
 *    tile once it is near the screen, the first tile's the story's own; none asked for a tile never near, none twice; a
 *    copy that never comes leaves the thumbnail; another width drawn drops the copies of the window before.
 *
 * Every name is made up; the real library is photographs of real people, many of them minors.
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { loadApp, FakeServer, click, closeAllApps, testClock, answer, REPO_ROOT, intersect, observed } from "./harness.mjs";
import { PHONE_PAGE, el, shown, settle, pill, tab } from "./phone-page.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const REPLIES = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "tests", "frontend", "fixtures", "today_replies.json"), "utf8"));
const fixture = (name) => answer(REPLIES[name].status, JSON.parse(JSON.stringify(REPLIES[name].reply)));
// The day, its cloud and the day narrowed to the cloud's person, as the real route answers them (tests/test_opening_today.py).
const HIDING = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "tests", "frontend", "fixtures", "today_hiding_replies.json"), "utf8"));
const hiding = (name) => answer(HIDING[name].status, JSON.parse(JSON.stringify(HIDING[name].reply)));

/** The phone's page on alpha, /api/today held until the test answers it (`out`, in the order sent); the rest from fixtures. */
async function phone(t, routes = {}, before = undefined) {
  const out = [];
  const server = new FakeServer()
    .on("/api/databases", { databases: ["alpha", "beta"] })
    .on("/api/today/cloud", () => fixture("cloud"))
    .on("/api/today/hidden", () => fixture("hidden"))
    .on("/api/today/hide", () => fixture("hide"))
    .on("/api/today/unhide", () => fixture("unhide"))
    .on("/api/today", (url) => new Promise((resolve) => out.push({ url, resolve })));
  for (const [match, body] of Object.entries(routes)) server.first(match, body);
  const ctx = await loadApp("phone", { t, server, url: PHONE_PAGE, before });
  return Object.assign(ctx, { out });
}

async function reply(ctx, at, name) {
  ctx.out[at].resolve(fixture(name));
  await settle(ctx);
}

async function press(ctx, element) {
  click(ctx.window, element);
  await settle(ctx);
}

const tiles = (ctx) => [...el(ctx, "today-years").querySelectorAll(".today-tile")].map((tile) => tile.textContent);
/** The tile pictures watched for their copies (the tiles themselves are watched by web/common/usage.js). */
const pictures = (ctx) => observed(ctx.window).filter((watched) => watched.tagName === "IMG");
const storyOpen = (ctx) => !el(ctx, "today-story").classList.contains("hidden");
const asked = (ctx, route) => ctx.server.calls.filter((call) => call.url.split("?")[0].endsWith(route));

afterEach(() => closeAllApps());

describe("Today on the phone", () => {
  test("the page opens on Today: a tile a year, the window in words, the cloud of 15; a chip opens its photos", async (t) => {
    const ctx = await phone(t);
    assert.deepEqual(shown(ctx), ["today"]);
    assert.equal(tab(ctx, "today").getAttribute("aria-current"), "page", "Today, the first tab, lit");
    assert.equal(ctx.out.length, 1);
    assert.match(ctx.out[0].url, /^\/alpha\/api\/today\?md=\d{2}-\d{2}&year=\d{4}&scope=day$/);
    assert.equal(el(ctx, "today-said").textContent, "Loading...");

    await reply(ctx, 0, "day");
    assert.deepEqual(tiles(ctx), ["7 years ago2019 · Pier"]);
    assert.equal(el(ctx, "today-heading").textContent, "June 14, 2019",
      "the years of the photos shown, not the years searched (2019 to 2025): one photo dated 1970 once made it 1970 to 2025");
    assert.match(asked(ctx, "/api/today/cloud")[0].url, /window=06-14\.\.06-14%2C2019\.\.2025&limit=15$/);
    const chips = [...el(ctx, "today-cloud").querySelectorAll(".today-chip")];
    assert.deepEqual(chips.map((chip) => chip.textContent), ["Coast", "Wren Halloway"], "a keyword its leaf, a person their name");

    const steps = ctx.window.history.length;
    await press(ctx, chips[1]);
    assert.deepEqual(shown(ctx), ["today"], "a chip narrows Today, as the desktop's cloud does; no Library search opens");
    assert.equal(ctx.window.history.length, steps, "no step of history: Back still leaves Today");
    assert.ok(!ctx.server.urls().some((u) => u.includes("/api/library/")), "the Grid is not read");
    assert.equal(ctx.out.length, 2, "the same day asked again");
    assert.deepEqual(JSON.parse(new URL(ctx.out[1].url, "http://x").searchParams.get("among")),
      { kind: "person", value: "People/Wren Halloway" });
  });

  test("a chip narrows Today to its photos; tapped again, Show all or another width shows them all", async (t) => {
    const ctx = await phone(t, { "/api/today/cloud": () => hiding("cloud") });
    const among = (at) => new URL(ctx.out[at].url, "http://x").searchParams.get("among");
    const chip = (name) => [...el(ctx, "today-cloud").querySelectorAll(".today-chip")].find((each) => each.textContent === name);
    const all = el(ctx, "today-all");
    ctx.out[0].resolve(hiding("today"));
    await settle(ctx);
    const every = tiles(ctx);
    assert.equal(every.length, 2, "2019 and 2020");
    assert.ok(all.classList.contains("hidden"), "nothing narrowed, no Show all");
    const clouds = asked(ctx, "/api/today/cloud").length;

    await press(ctx, chip("Wren Halloway"));
    assert.equal(chip("Wren Halloway").getAttribute("aria-pressed"), "true", "pressed at once, while her photos are asked");
    assert.equal(all.textContent, "Only Wren Halloway · Show all");
    assert.ok(!all.classList.contains("hidden"));
    ctx.out[1].resolve(hiding("today_wren"));
    await settle(ctx);
    assert.deepEqual(tiles(ctx), every.filter((tile) => tile.includes("2019")), "her photos alone: 2019");
    assert.equal(asked(ctx, "/api/today/cloud").length, clouds, "the cloud is the window's: kept, not asked again");
    assert.equal(chip("Wren Halloway").getAttribute("aria-pressed"), "true");

    await press(ctx, chip("Wren Halloway"));
    assert.equal(among(2), null, "tapped again: every photo");
    assert.equal(chip("Wren Halloway").getAttribute("aria-pressed"), "false");
    assert.ok(all.classList.contains("hidden"));
    ctx.out[2].resolve(hiding("today"));
    await settle(ctx);
    assert.equal(tiles(ctx).length, 2);

    await press(ctx, chip("Coast"));
    await press(ctx, chip("Coast"));   // tapped again before the narrowed reply came: every photo, and that reply dropped
    assert.notEqual(among(3), null);
    assert.equal(among(4), null);
    ctx.out[4].resolve(hiding("today"));
    ctx.out[3].resolve(hiding("today_wren"));
    await settle(ctx);
    assert.equal(tiles(ctx).length, 2, "the late narrowed reply is not drawn");

    await press(ctx, chip("Wren Halloway"));
    await press(ctx, all);
    assert.equal(among(6), null, "Show all asks for every photo");
    ctx.out[5].resolve(hiding("today_wren"));
    ctx.out[6].resolve(hiding("today"));
    await settle(ctx);
    assert.equal(tiles(ctx).length, 2);

    await press(ctx, chip("Wren Halloway"));
    // Her photos hidden from Today elsewhere since: the narrowed day holds none.
    ctx.out[7].resolve(answer(200, { ...HIDING.today_wren.reply, years: [] }));
    await settle(ctx);
    assert.equal(el(ctx, "today-said").textContent, "None of these photos has Wren Halloway now.");
    await press(ctx, el(ctx, "today-screen").querySelector(".today-menu-open"));
    await press(ctx, el(ctx, "today-sheet").querySelector('[data-scope="week"]'));
    assert.equal(among(8), null, "another width: every photo of it");
    assert.ok(all.classList.contains("hidden"));
  });

  test("rapid taps through a story: one step for the story, a tap a pick, past the last back to the tiles", async (t) => {
    const ctx = await phone(t);
    await reply(ctx, 0, "day");
    const steps = ctx.window.history.length;

    click(ctx.window, el(ctx, "today-years").querySelector(".today-tile"));
    click(ctx.window, el(ctx, "today-years").querySelector(".today-tile"));
    await settle(ctx);
    assert.ok(storyOpen(ctx));
    assert.equal(ctx.window.history.length, steps + 1, "two taps on a tile, one step");
    assert.ok(el(ctx, "tabs").classList.contains("hidden"), "the story has the screen to itself");
    assert.equal(el(ctx, "today-ago").textContent, "7 years ago");
    assert.equal(el(ctx, "today-segments").children.length, 2, "a segment a pick");
    assert.match(el(ctx, "today-picture").getAttribute("src"), /photo-thumb\?id=1/, "its thumbnail until the large copy loads");
    assert.ok(el(ctx, "today-play").classList.contains("hidden"), "a photo has no play mark");

    await press(ctx, el(ctx, "today-next"));
    assert.match(el(ctx, "today-picture").getAttribute("src"), /photo-thumb\?id=2/, "the clip's poster");
    assert.deepEqual([...el(ctx, "today-segments").children].map((s) => s.className), ["done", "on"]);
    await press(ctx, el(ctx, "today-back"));
    assert.match(el(ctx, "today-picture").getAttribute("src"), /photo-thumb\?id=1/, "the left of the story goes back");

    await press(ctx, el(ctx, "today-next"));
    await press(ctx, el(ctx, "today-next"));
    assert.ok(!storyOpen(ctx), "on from the last pick of the last year: the tiles again");
    assert.equal(ctx.window.history.length, steps + 1, "the taps added no step");
    assert.ok(!el(ctx, "tabs").classList.contains("hidden"));

    await press(ctx, el(ctx, "today-years").querySelector(".today-tile"));
    await settle(ctx, 7000);
    assert.match(el(ctx, "today-picture").getAttribute("src"), /photo-thumb\?id=2/, "the next pick after SLIDE_MS on its own");
  });

  test("a clip is its poster with a play mark, played where it is on a tap", async (t) => {
    const ctx = await phone(t);
    await reply(ctx, 0, "day");
    assert.match(el(ctx, "today-years").querySelector("img").getAttribute("src"), /photo-thumb\?id=1/, "the tile's cover is the photo");
    await press(ctx, el(ctx, "today-years").querySelector(".today-tile"));
    await press(ctx, el(ctx, "today-next"));
    assert.ok(!el(ctx, "today-play").classList.contains("hidden"));
    assert.equal(el(ctx, "today-clip").querySelector("video"), null, "nothing plays before the tap");
    assert.ok(!el(ctx, "today-picture").classList.contains("small"), "a clip's poster is all it has: never veiled");
    assert.ok(el(ctx, "today-picture").classList.contains("waiting"), "the photo before is not shown under the clip's words");
    el(ctx, "today-picture").dispatchEvent(new ctx.window.Event("error"));   // a poster that could not be made
    assert.ok(!el(ctx, "today-picture").classList.contains("waiting"), "shown as it came, not waited for again");

    await press(ctx, el(ctx, "today-play"));
    const video = el(ctx, "today-clip").querySelector("video");
    assert.ok(video);
    assert.match(video.getAttribute("src"), /^\/alpha\/api\/video-file\?id=2&/);
    await settle(ctx, 7000);
    assert.ok(el(ctx, "today-clip").querySelector("video"), "a clip playing is not turned past");
  });

  test("rapid presses of the width draw only the reply to the last, whichever lands last", async (t) => {
    const ctx = await phone(t);
    await reply(ctx, 0, "day");
    await press(ctx, el(ctx, "today-screen").querySelector(".today-menu-open"));
    assert.ok(!el(ctx, "today-sheet").classList.contains("hidden"), "the menu, a step of its own");
    click(ctx.window, el(ctx, "today-sheet").querySelector('[data-scope="week"]'));
    click(ctx.window, el(ctx, "today-sheet").querySelector('[data-scope="month"]'));
    await settle(ctx);
    assert.deepEqual(ctx.out.slice(1).map((o) => o.url.split("scope=")[1]), ["week", "month"]);

    await reply(ctx, 2, "fallback");
    await reply(ctx, 1, "day");
    assert.equal(el(ctx, "today-said").textContent, "No photos from past years on June 14: showing the week of June 14.");
    assert.deepEqual(tiles(ctx), ["5 years ago2021"], "the last asked, not the one that landed last");
  });

  test("another library chosen while Today is read: the page goes to it, the late reply moves no screen", async (t) => {
    const ctx = await phone(t);
    await press(ctx, pill(ctx));
    const beta = [...el(ctx, "library-list").querySelectorAll(".library-choice")].find((b) => b.textContent === "beta");
    await press(ctx, beta);
    assert.ok(ctx.consoleErrors.some((e) => /navigation/i.test(e && e.message ? e.message : String(e))), "another library is another page");
    await reply(ctx, 0, "day");
    assert.deepEqual(shown(ctx), ["library"]);
    assert.ok(!storyOpen(ctx));
  });

  test("a read that fails says the server's sentence, and Try again reads it again", async (t) => {
    const ctx = await phone(t);
    await reply(ctx, 0, "refused");
    assert.equal(el(ctx, "today-said").textContent, REPLIES.refused.reply.error);
    assert.deepEqual(tiles(ctx), []);
    assert.ok(!el(ctx, "today-retry").classList.contains("hidden"));

    await press(ctx, el(ctx, "today-retry"));
    await reply(ctx, 1, "day");
    assert.deepEqual(tiles(ctx), ["7 years ago2019 · Pier"]);
    assert.ok(el(ctx, "today-retry").classList.contains("hidden"));
  });

  test("the tiles are sharp: the story's copy for each tile near the screen, once, the old window's dropped", async (t) => {
    // Every image the page makes itself (a copy asked ahead of showing it), to answer as the browser would.
    const made = [];
    const ctx = await phone(t, {}, (window) => {
      const Native = window.Image;
      window.Image = function Image() {
        const img = new Native();
        made.push(img);
        return img;
      };
    });
    const copies = (size) => made.filter((img) => (img.getAttribute("src") || "").includes(`size=${size}`));
    // Three years, as the routes write them: the day's (a photo and a clip), the fallback's photo moved to a file of its own
    // (so the fallback's window drawn later holds none of these tiles), and a year of a clip alone.
    const day = JSON.parse(JSON.stringify(REPLIES.day.reply));
    // The two replies come from two sandboxes, each giving its photo id 1; one library gives two photos two ids, and a
    // copy is asked for by its id (#4293).
    day.years[0].picks[0] = { ...day.years[0].picks[0], id: 11, thumb: "/api/photo-thumb?id=11&v=0.0" };
    const other = JSON.parse(JSON.stringify(REPLIES.fallback.reply.years[0]));
    other.picks[0] = { ...other.picks[0], id: 7, path: "D:/Photos/2021/dune.jpg", thumb: "/api/photo-thumb?id=7&v=0.0" };
    const clipOnly = { ...JSON.parse(JSON.stringify(day.years[0])), year: 2017, picks: [day.years[0].picks[1]], more: 0 };
    day.years.push(other, clipOnly);
    ctx.out[0].resolve(answer(200, day));
    await settle(ctx);
    const pics = [...el(ctx, "today-years").querySelectorAll(".today-tile-pic")];
    assert.equal(pics.length, 3);
    assert.ok(pics.every((pic) => /photo-thumb/.test(pic.getAttribute("src"))), "each tile shows its thumbnail first, unveiled");
    assert.equal(pics[2].dataset.copy, undefined, "a year of a clip alone is its poster: no copy to ask");
    assert.deepEqual(pictures(ctx), pics.slice(0, 2), "the photos' tiles are watched");
    assert.equal(copies(1080).length, 0, "nothing asked before a tile is near the screen");

    await intersect(ctx.window, [pics[0]]);
    assert.equal(copies(1080).length, 1, "the wide first tile asks the story's own size; a tile never near asks nothing");
    assert.match(pics[0].getAttribute("src"), /photo-thumb/, "the thumbnail until the copy has loaded");
    copies(1080)[0].dispatchEvent(new ctx.window.Event("load"));
    assert.equal(pics[0].getAttribute("src"), copies(1080)[0].getAttribute("src"), "then the copy, in place");

    await intersect(ctx.window, [pics[1]]);
    const half = copies(1080).slice(1);
    assert.equal(half.length, 1, "a half tile asks the story's own size too: covered, a wide photo is drawn at its height");
    half[0].dispatchEvent(new ctx.window.Event("error"));   // a share asleep
    assert.match(pics[1].getAttribute("src"), /photo-thumb/, "a copy that never comes leaves the thumbnail");
    assert.equal(el(ctx, "today-said").textContent, "", "said by nothing");

    await press(ctx, pics[0].closest(".today-tile"));
    const story = el(ctx, "today-picture");
    const storyCopies = copies(1080).map((img) => img.getAttribute("src"));
    assert.equal(storyCopies.length, 3, "the story asks one copy");
    assert.equal(storyCopies[2], storyCopies[0], "the story asks the address the tile loaded: the browser's cache answers it");
    ctx.window.history.back();
    await settle(ctx);
    assert.ok(story.closest("#today-story").classList.contains("hidden"));

    // Drawn again with the same reply: the copy loaded is shown at once, nothing asked again.
    const before = made.length;
    const firstAgain = el(ctx, "today-years").querySelector(".today-tile-pic");
    assert.equal(firstAgain.getAttribute("src"), storyCopies[0], "the copy loaded, at once: no blink back to the thumbnail");
    await intersect(ctx.window, [firstAgain]);
    assert.equal(made.length, before, "no copy asked twice");
    assert.equal(firstAgain.getAttribute("src"), storyCopies[0]);

    // Another window drawn: the copies of the one before dropped, one on its way stopped.
    await intersect(ctx.window, [el(ctx, "today-years").querySelectorAll(".today-tile-pic")[1]]);
    const onItsWay = half[0];
    await press(ctx, el(ctx, "today-screen").querySelector(".today-menu-open"));
    await press(ctx, el(ctx, "today-sheet").querySelector('[data-scope="week"]'));
    await reply(ctx, 1, "fallback");
    assert.equal(onItsWay.getAttribute("src"), "", "a copy of the window before, on its way, is stopped");
    onItsWay.dispatchEvent(new ctx.window.Event("load"));
    const now = [...el(ctx, "today-years").querySelectorAll(".today-tile-pic")];
    assert.equal(now.length, 1);
    assert.match(now[0].getAttribute("src"), /photo-thumb/, "nothing of the window before lands on the new tiles");
    assert.deepEqual(pictures(ctx), now, "only the new window's tiles are watched");
  });

  test("hide the photo shown: said with an Undo, Today read again; the Hidden list lists what is hidden", async (t) => {
    const ctx = await phone(t);
    await reply(ctx, 0, "day");
    await press(ctx, el(ctx, "today-years").querySelector(".today-tile"));
    await press(ctx, el(ctx, "today-story").querySelector(".today-menu-open"));
    const sheet = el(ctx, "today-sheet");
    assert.ok(!sheet.classList.contains("hidden"));
    const hides = [...el(ctx, "today-hides").children].map((b) => b.textContent);
    assert.equal(hides[0], "This photo");
    assert.ok(hides.includes("Wren Halloway"), "a person of the cloud can be hidden");
    const listed = el(ctx, "today-hidden");
    assert.match(listed.querySelector("img").getAttribute("src"), /photo-thumb\?id=1/);
    assert.match(listed.textContent, /Wren Halloway/);

    await press(ctx, el(ctx, "today-hides").firstChild);
    assert.deepEqual(asked(ctx, "/api/today/hide").map((call) => call.body), [{ photo: 1 }]);
    assert.ok(sheet.classList.contains("hidden"), "the menu closes over the story");
    assert.equal(ctx.out.length, 2, "Today read again, the photo gone from it");
    const toast = el(ctx, "edit-toasts").querySelector(".edit-toast");
    assert.match(toast.textContent, /Hidden from Today: the photo\./);

    await press(ctx, toast.querySelector(".edit-undo"));
    assert.deepEqual(asked(ctx, "/api/today/unhide").map((call) => call.body), [{ photo: 1 }], "Undo is an unhide");
    assert.equal(ctx.out.length, 3);
  });
});
