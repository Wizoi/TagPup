/**
 * Owner scenario (I21): moving between the pages by the rail (web/common/rail.js; docs/plans/workbench-cut-3-the-rail.md,
 * cut 3a; docs/plans/on-this-day.md, cut 8). TagPup, TagTuner and Status wear a column of the pages there are -- Home,
 * Browse, Faces, Tags and, at its foot, Status and Settings -- with the page shown marked current; the phone's page has
 * none. Each app's address is the server's
 * (/api/apps), so TagTuner on its own port goes to TagPup's; an app the server names none of is a disabled entry saying
 * why, reached by Tab. A move to another page asks what the pill's choice of a library asks (the folder open, the changes
 * waiting): No stays; rapid clicks, and a click while it is asked, make one navigation, to the last. Home (On This Day)
 * is what TagPup's page opens on; pressed over a folder it opens over it, `#today` in the address, nothing asked and no
 * step of history, and Browse is the way back; TagTuner's and Status's Home is TagPup's. Fictional library names only.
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
const APPS = { this: "tagpup", apps: { tagpup: `http://localhost:8090/${LIBRARY}/`, tuner: `http://localhost:8080/${LIBRARY}/` } };

function server({ apps = APPS } = {}) {
  return new FakeServer()
    .on("/api/apps", apps)
    .on("/api/databases", { databases: [LIBRARY, "cedar-yard"] })
    .on("/api/tags", []).on("/api/people", []).on("/api/taxonomy/tree", [])
    .on("/api/folder/index-status", { status: "completed", percent: 100, message: "Ready" })
    .on("/api/today", { years: [], fallback: null });
}

const PAGE_URL = { tagpup: `http://localhost:8090/${LIBRARY}/`, tagtuner: `http://localhost:8080/${LIBRARY}/`,
  activity: "http://localhost:8080/activity/" };

async function open(app, t, { url = PAGE_URL[app], ...options } = {}) {
  const ctx = await loadApp(app, { t, url, server: server(options) });
  await flush(ctx.window, 4);
  ctx.entry = (id) => ctx.document.querySelector(`.rail [data-rail="${id}"]`);
  ctx.current = () => [...ctx.document.querySelectorAll(".rail [aria-current=page]")].map((a) => a.dataset.rail);
  ctx.going = () => [...ctx.document.querySelectorAll(".rail .going")].map((a) => a.dataset.rail);
  ctx.navigations = () => ctx.consoleErrors.filter((e) => /navigation/i.test(e && e.message ? e.message : String(e))).length;
  ctx.press = async (id) => { click(ctx.window, ctx.entry(id)); await flush(ctx.window, 4); };
  return ctx;
}

describe("every desktop page wears the rail, and the phone's does not", () => {
  for (const [app, current] of [["tagpup", "home"], ["tagtuner", "faces"], ["activity", "status"]]) {
    test(`${app}: the pages there are, in order, ${current} current, each where the server says`, async (t) => {
      const ctx = await open(app, t);
      const rail = ctx.document.querySelector("nav.rail");
      assert.equal(rail.getAttribute("aria-label"), "Pages");
      assert.deepEqual([...rail.querySelectorAll("a")].map((a) => a.textContent), ["Home", "Browse", "Faces", "Tags", "Status", "History", "Users", "Settings"]);
      assert.deepEqual(ctx.current(), [current]);
      assert.ok(ctx.document.body.classList.contains("with-rail"));
      assert.equal(ctx.entry("status").getAttribute("href"), "/activity/");
      assert.ok(ctx.entry("status").classList.contains("rail-foot"));
      // The foot is gathered: only its first entry takes the free height (#4085, the owner's screenshot).
      const css = fs.readFileSync(path.join(REPO_ROOT, "web", "common", "chrome.css"), "utf8");
      assert.match(css, /\.rail-entry:not\(\.rail-foot\) \+ \.rail-foot \{\s*margin-top: auto;/);
      assert.doesNotMatch(css, /(^|\n)\.rail-foot \{\s*margin-top: auto;/, "every foot entry pushed down spreads them");
      if (app !== "tagtuner") assert.equal(ctx.entry("faces").getAttribute("href"), APPS.apps.tuner);
      if (app !== "tagpup") {
        assert.equal(ctx.entry("browse").getAttribute("href"), APPS.apps.tagpup, "TagTuner's port spelled TagPup's");
        assert.equal(ctx.entry("home").getAttribute("href"), APPS.apps.tagpup + "#today", "Home is TagPup's Home");
        assert.equal(ctx.entry("home").querySelector("use").getAttribute("href").split("#")[1], "home", "a home icon");
      }
      const asked = ctx.server.urls().filter((u) => u.includes("/api/apps"));
      assert.deepEqual(asked, [app === "activity" ? "/api/apps" : `/${LIBRARY}/api/apps`], "asked once, for this library");
    });
  }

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

  test("an app the server names none of is shown disabled, says why, is reached by Tab, and goes nowhere", async (t) => {
    const ctx = await open("tagtuner", t, { apps: { this: "tuner", apps: {} } });
    const browse = ctx.entry("browse");
    assert.equal(browse.getAttribute("aria-disabled"), "true");
    assert.equal(browse.hasAttribute("href"), false);
    assert.match(browse.title, /could not say where TagPup is/);
    assert.ok(tabOrder(ctx.document).includes(browse), "a disabled entry is out of the order of Tab");
    ctx.server.on("/api/apps", APPS);
    await ctx.press("browse");
    assert.equal(ctx.navigations(), 0, "a disabled entry went somewhere");
    assert.equal(ctx.server.urls().filter((u) => u.includes("/api/apps")).length, 1, "asked again while the answer was kept");
  });

  test("a read of where the apps are that failed is asked again at the next click, which then goes", async (t) => {
    let asked = 0;
    const ctx = await open("activity", t, { apps: () => (asked++ ? APPS : answer(500, { error: "busy" })) });
    assert.equal(ctx.entry("faces").getAttribute("aria-disabled"), "true");
    await ctx.press("faces");
    assert.equal(asked, 2, "the failed read was not asked again");
    assert.equal(ctx.entry("faces").getAttribute("href"), APPS.apps.tuner);
    assert.equal(ctx.navigations(), 1);
    assert.deepEqual(ctx.going(), ["faces"]);
  });

  test("by keyboard: the rail comes after the header and before the page", async (t) => {
    const ctx = await open("tagtuner", t);
    const order = tabOrder(ctx.document);
    const pill = order.indexOf(ctx.document.querySelector(".chrome-pill-button"));
    const rail = order.filter((el) => el.closest(".rail")).map((el) => el.dataset.rail);
    assert.deepEqual(rail, ["home", "browse", "faces", "tags", "status", "history", "users", "settings"]);
    assert.ok(pill >= 0 && pill < order.indexOf(ctx.entry("home")), "the rail comes before the header");
    const afterRail = order[order.indexOf(ctx.entry("settings")) + 1];
    assert.ok(afterRail && !ctx.document.getElementById("chrome").contains(afterRail), nameOf(afterRail));
  });
});

describe("moving to another page", () => {
  test("a click on the current entry does nothing; rapid clicks make one navigation, to the first gone", async (t) => {
    const ctx = await open("tagtuner", t);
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
    const ctx = await open("tagtuner", t);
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
