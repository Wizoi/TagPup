/**
 * Owner scenario (I21): moving between the pages by the rail (web/common/rail.js; docs/plans/workbench-cut-3-the-rail.md,
 * cut 3a; docs/plans/on-this-day.md, cut 8). TagPup, its Faces page and Status wear a column of the pages there are --
 * Home, Browse, Faces, Tags and, at its foot, Status and Settings -- with the page shown marked current; the phone's
 * page has none. Every page is the one server's, so each entry is an address on it, asked of no one: a page under this
 * library's address (Faces at /<library>/faces/), and from Status, which is no library's, under the library opened
 * last, else the address naming none. A move to another page asks what the pill's choice of a library asks (the folder
 * open, the changes waiting): No stays; rapid clicks, and a click while it is asked, make one navigation, to the last.
 * Home (On This Day) is what TagPup's page opens on; pressed over a folder it opens over it, `#today` in the address,
 * nothing asked and no step of history, and Browse is the way back; the Faces page's and Status's Home is TagPup's.
 * Fictional library names only.
 */
import { test, describe, afterEach, beforeEach } from "node:test";
import assert from "node:assert/strict";
import {
  loadApp, FakeServer, flush, click, closeAllApps, openFolder, photoRecord, pageExports, fromThePill, testClock, answer, answerDialogs, LEAVE_OPEN,
} from "./harness.mjs";
import { tabOrder, nameOf } from "./tab-order.mjs";
import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT } from "./harness.mjs";

beforeEach((t) => testClock(t));
afterEach(() => closeAllApps());

const LIBRARY = "birch-lane";

/** Two folders, the one of the photos taken last first, as /api/library/recent-folders answers. */
const RECENT = {
  folders: [
    { path: "D:\\Pictures\\2026-12-09 - Lantern walk", name: "2026-12-09 - Lantern walk", count: 14,
      newest: "2026:12:09 20:27:46", oldest: "2026:12:09 18:02:10",
      photos: [{ id: 41, thumb: "/api/photo-thumb?id=41&v=1" }, { id: 40, thumb: "/api/photo-thumb?id=40&v=1" }] },
    { path: "D:\\Pictures\\Autumn regatta", name: "Autumn regatta", count: 93,
      newest: "2026:12:02 11:00:00", oldest: "2026:09:12 09:00:00",
      photos: [{ id: 7, thumb: "/api/photo-thumb?id=7&v=1" }] },
  ],
};

function server() {
  return new FakeServer()
    .on("/api/databases", { databases: [LIBRARY, "cedar-yard"] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/today", { years: [], fallback: null })
    .on("/api/library/recent-folders", RECENT);
}

const PAGE_URL = { tagpup: `http://localhost:8090/${LIBRARY}/`, faces: `http://localhost:8090/${LIBRARY}/faces/`,
  activity: "http://localhost:8090/activity/" };

/** `app` opened at its address; `remembered` the library this browser opened last (web/common/library.js). */
async function open(app, t, { url = PAGE_URL[app], remembered = LIBRARY } = {}) {
  const before = (window) => { if (remembered) window.localStorage.setItem("tagpup.library", remembered); };
  const ctx = await loadApp(app, { t, url, server: server(), before });
  await flush(ctx.window, 4);
  ctx.entry = (id) => ctx.document.querySelector(`.rail [data-rail="${id}"]`);
  ctx.current = () => [...ctx.document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail);
  ctx.going = () => [...ctx.document.querySelectorAll(".rail .going")].map((a) => a.dataset.rail);
  ctx.navigations = () => ctx.consoleErrors.filter((e) => /navigation/i.test(e && e.message ? e.message : String(e))).length;
  ctx.press = async (id) => { click(ctx.window, ctx.entry(id)); await flush(ctx.window, 4); };
  return ctx;
}

/** Where each entry goes, by its id. */
const hrefs = (ctx) => Object.fromEntries([...ctx.document.querySelectorAll(".rail > a")].map((a) => [a.dataset.rail, a.getAttribute("href")]));

describe("every desktop page wears the rail, and the phone's does not", () => {
  for (const [app, current] of [["tagpup", "home"], ["faces", "faces"], ["activity", "status"]]) {
    test(`${app}: the pages there are, in order, ${current} current, each an address of this server`, async (t) => {
      // From Status the library is the one opened last: another than the one of the other pages' address, so a
      // Status page that took its library from anywhere but this browser's memory would show.
      const ctx = await open(app, t, { remembered: app === "activity" ? LIBRARY : "cedar-yard" });
      const rail = ctx.document.querySelector("nav.rail");
      assert.equal(rail.getAttribute("aria-label"), "Pages");
      assert.deepEqual([...rail.querySelectorAll(":scope > a")].map((a) => a.textContent), ["Home", "Recent", "Browse", "Faces", "Tags", "Status", "History", "Users", "Settings"]);
      assert.deepEqual(ctx.current(), [current]);
      assert.ok(ctx.document.body.classList.contains("with-rail"));
      assert.ok(ctx.entry("status").classList.contains("rail-foot"));
      // The foot is gathered, whichever of its entries a role shows: one spacer before its first takes the free height
      // (#4085, the owner's screenshot); a viewer, shown none of Status, History, Users and Settings, still has Account
      // and Sign out at the bottom.
      const css = fs.readFileSync(path.join(REPO_ROOT, "web", "common", "chrome.css"), "utf8");
      assert.match(css, /\.rail-spacer \{\s*flex: 1 1 auto;/);
      assert.doesNotMatch(css, /(^|\n)\.rail-foot \{\s*margin-top: auto;/, "every foot entry pushed down spreads them");
      const spacers = [...rail.querySelectorAll(":scope > .rail-spacer")];
      assert.equal(spacers.length, 1);
      assert.equal(spacers[0].nextElementSibling, ctx.entry("status"), "the spacer stands before the foot's first entry");
      // Home and Browse are TagPup's page of the library, with the view's hash, from every page.
      assert.deepEqual(hrefs(ctx), {
        home: `/${LIBRARY}/#today`, recent: `/${LIBRARY}/#recent`, browse: `/${LIBRARY}/`, faces: `/${LIBRARY}/faces/`, tags: `/${LIBRARY}/workbench/#tags`,
        status: "/activity/", history: `/${LIBRARY}/workbench/#history`, users: `/${LIBRARY}/workbench/#users`,
        settings: `/${LIBRARY}/workbench/#settings`,
      });
      assert.equal(ctx.entry("home").querySelector("use").getAttribute("href").split("#")[1], "home", "a home icon");
      assert.deepEqual(ctx.server.urls().filter((u) => /\/api\/apps\b/.test(u)), [], "where the pages are was asked of the server");
    });
  }

  test("Status with no library opened yet: each page's address names none, and the server chooses", async (t) => {
    const ctx = await open("activity", t, { remembered: null });
    const { home, browse, faces, tags } = hrefs(ctx);
    assert.deepEqual({ home, browse, faces, tags }, { home: "/#today", browse: "/", faces: "/faces/", tags: "/workbench/#tags" });
    await ctx.press("faces");
    assert.equal(ctx.navigations(), 1);
    assert.deepEqual(ctx.going(), ["faces"]);
  });

  test("the strip of the batches stands clear of the rail's foot", () => {
    // Fixed at the window's bottom left, over Status, while a batch ran (the strip is above the rail).
    const css = (name) => fs.readFileSync(path.join(REPO_ROOT, "web", "common", name), "utf8");
    const width = css("chrome.css").match(/body\.with-rail\s*\{[^}]*?(--rail-width):/);
    assert.ok(width, "chrome.css sets no --rail-width on body.with-rail");
    const strip = css("batch-strip.css").match(/\.batch-strip\s*\{[^}]*?\bleft:\s*([^;]+);/)[1];
    assert.equal(strip.trim(), "calc(var(--rail-width, 0px) + 16px)");
  });

  test("the phone's page has no rail", async (t) => {
    const ctx = await loadApp("phone", { t, url: `http://localhost:8090/${LIBRARY}/mobile.html`, server: server() });
    assert.equal(ctx.document.querySelector(".rail"), null);
  });

  test("by keyboard: the rail comes after the header and before the page", async (t) => {
    const ctx = await open("faces", t);
    const order = tabOrder(ctx.document);
    const pill = order.indexOf(ctx.document.querySelector(".chrome-pill-button"));
    const rail = order.filter((el) => el.closest(".rail")).map((el) => el.dataset.rail);
    assert.deepEqual(rail, ["home", "recent", "browse", "faces", "tags", "status", "history", "users", "settings"]);
    assert.ok(pill >= 0 && pill < order.indexOf(ctx.entry("home")), "the rail comes before the header");
    const afterRail = order[order.indexOf(ctx.entry("settings")) + 1];
    assert.ok(afterRail && !ctx.document.getElementById("chrome").contains(afterRail), nameOf(afterRail));
  });
});

describe("moving to another page", () => {
  test("a click on the current entry does nothing; rapid clicks make one navigation, to the first gone", async (t) => {
    const ctx = await open("faces", t);
    await ctx.press("faces");
    assert.equal(ctx.navigations(), 0, "the page shown was gone to again");
    click(ctx.window, ctx.entry("browse"));
    click(ctx.window, ctx.entry("status"));
    click(ctx.window, ctx.entry("home"));
    await flush(ctx.window, 4);
    assert.equal(ctx.navigations(), 1);
    assert.deepEqual(ctx.going(), ["browse"]);
  });

  test("a Ctrl click opens a new tab by the browser and leaves this page as it is", async (t) => {
    const ctx = await open("faces", t);
    ctx.entry("browse").dispatchEvent(new ctx.window.MouseEvent("click", { bubbles: true, cancelable: true, ctrlKey: true }));
    await flush(ctx.window, 4);
    assert.deepEqual(ctx.going(), []);
  });

  test("TagPup with a folder open asks the pill's question: No stays with the folder, yes goes once", async (t) => {
    const ctx = await open("tagpup", t);
    ctx.server.on("/api/folder/scan", [photoRecord({ filename: "a.jpg" })]);
    await openFolder(ctx, "D:/Pictures/Regatta");
    const { state } = pageExports(ctx.window, "web/tagpup/state.js");
    const asked = [];
    // The question is TagPup's own (web/common/dialog.js): its words kept, answered `ctx.answer`.
    ctx.answer = false;
    answerDialogs(ctx, (question) => { asked.push(question.message); return ctx.answer; });
    await ctx.press("faces");
    assert.equal(asked.length, 1);
    assert.match(asked[0], /^Leave this folder for Faces\?/, "the rail's question is not the move it makes");
    assert.doesNotMatch(asked[0], /another library/);
    assert.equal(ctx.navigations(), 0);
    assert.equal(state.scannedFolder, "D:/Pictures/Regatta");
    ctx.answer = true;
    await ctx.press("status");
    assert.equal(asked.length, 2);
    assert.equal(ctx.navigations(), 1);
    assert.deepEqual(ctx.going(), ["status"]);
  });

  test("a second click while the folder's question is open asks nothing more, and yes goes where the last click went", async (t) => {
    const ctx = await open("tagpup", t);
    ctx.server.on("/api/folder/scan", [photoRecord({ filename: "a.jpg" })]);
    await openFolder(ctx, "D:/Pictures/Regatta");
    const dialogs = answerDialogs(ctx, LEAVE_OPEN);
    await ctx.press("faces");
    await ctx.press("status");
    await ctx.press("faces");
    assert.equal(ctx.document.querySelectorAll(".page-question").length, 1, "a second click asked again");
    assert.equal(dialogs.asked.length, 1);
    assert.equal(ctx.navigations(), 0, "a click went while the question was open");
    click(ctx.window, ctx.document.querySelector(".page-question .btn-primary"));
    await flush(ctx.window, 6);
    assert.equal(ctx.navigations(), 1);
    assert.deepEqual(ctx.going(), ["faces"], "the last click is not where it went");
  });

  test("a click while a bulk edit out is asked about replaces where it goes; a pill choice after it too", async (t) => {
    const records = Array.from({ length: 50 }, (_, i) => photoRecord({ filename: `IMG_${i}.JPG`, path: `D:\\Pictures\\Regatta\\IMG_${i}.JPG`, tags: [] }));
    const held = [];
    const ctx = await open("tagpup", t);
    // The folder's selection edit (bulk-edit.js) and the folder's question about leaving (folder.js), the page's own, OK; the
    // question about the edit out is the test's.
    const bulk = (question) => question.choices.some(([value]) => value === "ok");
    answerDialogs(ctx, (question) => (bulk(question) ? true : LEAVE_OPEN));
    // The edit is out: its request not answered.
    ctx.server.on("/api/folder/scan", records).on("/api/library/bulk-edit", () => new Promise((resolve) => held.push(resolve)))
      .on("/api/taxonomy/create", { success: true });
    await openFolder(ctx, "D:\\Pictures\\Regatta");
    ctx.document.getElementById("select-all-thumbnails").click();
    await flush(ctx.window, 4);
    ctx.document.getElementById("bulk-add-tags-input").value = "Events/Regatta";
    ctx.document.getElementById("btn-bulk-add-tags").click();
    await flush(ctx.window, 8);
    assert.equal(held.length, 1, "the bulk edit was not sent");
    await ctx.press("faces");
    const question = ctx.document.querySelector(".waiting-changes-modal.active");
    assert.ok(question, "the bulk edit out was not asked about");
    assert.match(question.textContent, /Faces opens in a new page/);
    assert.doesNotMatch(question.textContent, /Another library/);
    await ctx.press("status");
    assert.equal(ctx.navigations(), 0, "a second click went while the first was asked");
    question.querySelector("[data-choice='leave']").click();
    await flush(ctx.window, 8);
    assert.equal(ctx.navigations(), 1);
    assert.deepEqual(ctx.going(), ["status"], "the last click is not where it went");
    await fromThePill(ctx, "cedar-yard");
    assert.equal(ctx.navigations(), 1, "a choice of library after the page went made a second navigation");
  });
});

describe("Home on TagPup's page", () => {
  test("opens over the folder with nothing asked and no step of history; Browse closes it", async (t) => {
    const ctx = await open("tagpup", t);
    ctx.server.on("/api/folder/scan", [photoRecord({ filename: "a.jpg" })]);
    await openFolder(ctx, "D:/Pictures/Regatta");
    const dialogs = answerDialogs(ctx, LEAVE_OPEN);   // the page's own questions (web/common/dialog.js): none
    const steps = ctx.window.history.length;
    await ctx.press("home");
    assert.equal(ctx.document.getElementById("today-page").hidden, false, "Home did not open");
    assert.equal(ctx.window.location.hash, "#today");
    assert.deepEqual(ctx.current(), ["home"]);
    assert.deepEqual(dialogs.asked.map((q) => q.message), [], "Home asked something");
    assert.equal(ctx.navigations(), 0);
    assert.equal(ctx.window.history.length, steps, "a step of history the page's Back would walk");
    const { state } = pageExports(ctx.window, "web/tagpup/state.js");
    assert.equal(state.scannedFolder, "D:/Pictures/Regatta");
    await ctx.press("browse");
    assert.equal(ctx.document.getElementById("today-page").hidden, true);
    assert.equal(ctx.window.location.hash, "");
    assert.equal(state.scannedFolder, "D:/Pictures/Regatta", "Browse is not the folder left under Home");
  });

  test("from a page naming no library, Home goes to the remembered library with #today once", async (t) => {
    // Status's rail gives TagPup's page with no library plus #today; the redirect to the remembered library added the hash
    // again to an address that already carries it (`#today#today`: Today did not open). jsdom cannot follow the redirect,
    // so: the address is libraryAddress's alone, and nothing in web/ adds to it.
    const ctx = await open("tagpup", t, { url: "http://localhost:8090/#today" });
    const { libraryAddress } = pageExports(ctx.window, "web/common/library.js");
    assert.equal(libraryAddress(LIBRARY), `/${LIBRARY}/#today`);
    const added = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const file = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(file);
        else if (file.endsWith(".js") && /libraryAddress\([^)]*\)\s*\+/.test(fs.readFileSync(file, "utf8"))) added.push(file);
      }
    };
    walk(path.join(REPO_ROOT, "web"));
    assert.deepEqual(added, [], "an address added to after libraryAddress made it whole");
  });

  test("an address with #today, as another page's rail gives it, opens Home", async (t) => {
    const ctx = await open("tagpup", t, { url: `${PAGE_URL.tagpup}#today` });
    assert.equal(ctx.document.getElementById("today-page").hidden, false);
    assert.deepEqual(ctx.current(), ["home"]);
    assert.ok(ctx.server.urls().some((u) => u.includes("/api/today")), "Today was not asked");
  });
});

describe("Recent on TagPup's page", () => {
  test("the rail's Recent shows the folders of the photos taken last, newest first, and Home closes it", async (t) => {
    const ctx = await open("tagpup", t);
    const steps = ctx.window.history.length;
    await ctx.press("recent");
    await flush(ctx.window, 4);
    const page = ctx.document.getElementById("recent-page");
    assert.equal(page.hidden, false, "Recent did not open");
    assert.equal(ctx.window.location.hash, "#recent");
    assert.deepEqual(ctx.current(), ["recent"]);
    assert.equal(ctx.document.getElementById("today-page").hidden, true, "Home stayed open under Recent");
    assert.equal(ctx.window.history.length, steps, "a step of history the page's Back would walk");
    const cards = [...page.querySelectorAll(".recent-card")];
    assert.deepEqual(cards.map((card) => card.querySelector(".recent-name").textContent), ["2026-12-09 - Lantern walk", "Autumn regatta"]);
    assert.deepEqual(cards.map((card) => card.querySelector(".recent-when").textContent),
      ["Dec 9, 2026 \u00b7 14 photos", "Sep 12 \u2013 Dec 2, 2026 \u00b7 93 photos"]);
    assert.equal(cards[0].querySelectorAll("img").length, 2);
    assert.ok(cards[0].querySelector("img").getAttribute("src").startsWith(`/${LIBRARY}/api/photo-thumb?id=41`), "the thumbnail is not the library's");
    await ctx.press("home");
    assert.equal(page.hidden, true, "Home left Recent open");
    assert.equal(ctx.document.getElementById("today-page").hidden, false);
  });

  test("a card opens its folder's photos in the grid, and Back comes back to Recent", async (t) => {
    const ctx = await open("tagpup", t, { url: `${PAGE_URL.tagpup}#recent` });
    ctx.server.on("/api/library/ids", { ids: [7], total: 1 });
    ctx.server.on("/api/library/cards", { cards: [] });
    await flush(ctx.window, 4);
    const page = ctx.document.getElementById("recent-page");
    assert.equal(page.hidden, false, "an address with #recent did not open Recent");
    assert.equal(ctx.document.getElementById("today-page").hidden, true, "Home opened over an address naming Recent");
    const card = [...page.querySelectorAll(".recent-card")][1];
    card.click();
    await flush(ctx.window, 8);
    assert.equal(page.hidden, true, "the grid opened under Recent");
    assert.equal(ctx.window.location.hash, "");
    const asked = ctx.server.urls().filter((u) => u.includes("/api/library/ids")).map((u) => new URL(u, "http://localhost").searchParams);
    assert.deepEqual(asked.map((q) => [q.get("kind"), q.get("folder") || q.get("value"), q.get("recursive")]),
      [["folder", "D:\\Pictures\\Autumn regatta", "0"]], "the folder's own photos were not asked by its path");
    ctx.window.history.back();
    await flush(ctx.window, 8);
    assert.equal(ctx.window.location.hash, "#recent");
    assert.equal(page.hidden, false, "Back did not come back to Recent");
  });

  test("a card of the folder already open under Recent shows it again", async (t) => {
    const ctx = await open("tagpup", t, { url: `${PAGE_URL.tagpup}#recent` });
    ctx.server.on("/api/library/ids", { ids: [7], total: 1 });
    ctx.server.on("/api/library/cards", { cards: [] });
    await flush(ctx.window, 4);
    const page = ctx.document.getElementById("recent-page");
    page.querySelectorAll(".recent-card")[1].click();
    await flush(ctx.window, 8);
    await ctx.press("recent");
    await flush(ctx.window, 4);
    assert.equal(page.hidden, false);
    page.querySelectorAll(".recent-card")[1].click();
    await flush(ctx.window, 8);
    assert.equal(page.hidden, true, "the card did nothing: its folder was open under Recent");
    assert.equal(ctx.window.location.hash, "");
  });

  test("a grid opened from Recent offers no way back to On This Day", async (t) => {
    const ctx = await open("tagpup", t);
    ctx.server.on("/api/library/ids", { ids: [7], total: 1 });
    ctx.server.on("/api/library/cards", { cards: [] });
    await ctx.press("home");
    const { leaveTodayFor } = pageExports(ctx.window, "web/tagpup/today-page.js");
    leaveTodayFor({ kind: "year", value: 2024, recursive: false });
    await flush(ctx.window, 8);
    ctx.window.history.back();
    await flush(ctx.window, 8);
    assert.equal(ctx.window.location.hash, "#today", "Back did not come back to On This Day");
    await ctx.press("recent");
    await flush(ctx.window, 4);
    ctx.document.getElementById("recent-page").querySelectorAll(".recent-card")[1].click();
    await flush(ctx.window, 8);
    const crumbs = [...ctx.document.querySelectorAll(".back-to-today")];
    assert.ok(crumbs.length && crumbs.every((crumb) => crumb.hidden), "Back to On This Day offered on a grid opened from Recent");
  });

  test("only the last ask's reply is drawn: a slow first read answered after a second is not", async (t) => {
    const ctx = await open("tagpup", t);
    let release;
    const slow = new Promise((resolve) => { release = resolve; });
    let asks = 0;
    ctx.server.first("/api/library/recent-folders", () => {
      asks += 1;
      return asks === 1 ? slow.then(() => ({ folders: [RECENT.folders[1]] })) : { folders: [RECENT.folders[0]] };
    });
    await ctx.press("recent");
    await ctx.press("home");
    await ctx.press("recent");
    await flush(ctx.window, 4);
    release();
    await flush(ctx.window, 8);
    const names = [...ctx.document.querySelectorAll("#recent-list .recent-name")].map((name) => name.textContent);
    assert.deepEqual(names, ["2026-12-09 - Lantern walk"], "the first, slower reply was drawn over the last");
  });

  test("a read that fails says so", async (t) => {
    const ctx = await open("tagpup", t);
    ctx.server.first("/api/library/recent-folders", () => answer(409, { error: "This library's root has no location on this machine." }));
    await ctx.press("recent");
    await flush(ctx.window, 4);
    const said = ctx.document.getElementById("recent-said");
    assert.ok(said.classList.contains("problem"));
    assert.equal(said.textContent, "This library's root has no location on this machine.");
  });
});

/** The deleted gear menu's names (e742122e), not the word: a photographer's camera gear is no menu (#4072). */
const GEAR_MENU = /gear-menu|gear-version|gear-by-app|btn-gear|(?:open|via|wire)\w*Gear|gearOf|gearItems?|\bGEAR\b|\.gear\b/;

describe("the rail is the one way to every page (cut 3f, DECISIONS 2026-12-08, THE GEAR IS DELETED)", () => {
  test("the guard names the deleted menu and lets camera gear be", () => {
    assert.ok(["gear-menu", "btn-gear", "openFromGear(x)", "wireTunerGear", "gearItems", "x.gear.js"].every((text) => GEAR_MENU.test(text)));
    assert.ok(!["a photographer's camera gear", "Gear", "gears"].some((text) => GEAR_MENU.test(text)));
  });

  test("no gear in web/: no menu of the other pages beside the rail, nor a word of one", async () => {
    const fs = await import("node:fs");
    const path = await import("node:path");
    const { REPO_ROOT } = await import("./harness.mjs");
    const named = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (/^gear\.(js|css)$/.test(entry.name) || (/\.(js|mjs|html|css)$/.test(entry.name) && GEAR_MENU.test(fs.readFileSync(full, "utf8")))) {
          named.push(path.relative(REPO_ROOT, full));
        }
      }
    };
    walk(path.join(REPO_ROOT, "web"));
    assert.deepEqual(named, []);
  });
});
