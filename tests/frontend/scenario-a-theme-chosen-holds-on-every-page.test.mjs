/**
 * Scenario I17: a theme chosen on one page holds on every page of this browser (docs/plans/workbench-first-slice.md, S1).
 *
 * The owner ticks Light on the library's Settings page, under "This browser": it turns light at once, and nothing of the
 * library is written. TagTuner on the other port and the Activity page then open light, and so does TagPup loaded again:
 * the choice is one cookie of this host (web/common/theme-early.js), and a cookie ignores the port. The phone, through
 * Tailscale Serve a host of its own, opens dark; and opened on this PC's own host it is dark too, as its theme colour
 * and manifest are: the phone wears dark until it has a More screen (owner, 2026-12-07; #3896). A second tab already
 * open keeps its look until it is loaded again. No cookie, or any value but "light", is dark; the system's preference
 * is never asked.
 *
 * Each page is the real one in jsdom, all of them on one CookieJar: one browser, many tabs.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { CookieJar } from "jsdom";
import { loadApp, FakeServer, flush, click, closeAllApps } from "./harness.mjs";

afterEach(() => closeAllApps());

const LIBRARY = "ridge-track";
const TAGPUP = `http://localhost:8090/${LIBRARY}/`;
const SETTINGS_PAGE = `http://localhost:8090/${LIBRARY}/workbench/#settings`;
const TAGTUNER = `http://localhost:8080/${LIBRARY}/`;
const ACTIVITY = "http://localhost:8090/activity/?every=5000";
const PHONE = `http://desktop-pc.example-tailnet.ts.net/${LIBRARY}/mobile.html`;
const PHONE_ON_THIS_PC = `http://localhost:8090/${LIBRARY}/mobile.html`;
const SETTINGS = { library: LIBRARY, stamped: true, groups: [] };

/** What any of the pages asks at start, answered enough to start; the settings of a library with none to show. */
function server() {
  return new FakeServer()
    .on("/api/apps", { this: "tagpup", apps: {} })
    .on("/api/databases", { databases: [LIBRARY] })
    .on("/api/taxonomy/tree", [])
    .on("/api/settings", SETTINGS);
}

function open(page, url, jar, t) {
  return loadApp(page, { t, url, server: server(), cookieJar: jar });
}

/** The set the page wears: "light" where <html> says so, else the dark of :root. */
function worn(ctx) {
  return ctx.document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

/** The Settings page of the library, opened in this browser: its Light box. */
async function openSettings(jar, t) {
  const ctx = await open("workbench", SETTINGS_PAGE, jar, t);
  await flush(ctx.window, 6);
  return { ctx, light: ctx.document.getElementById("setting-theme-light") };
}

async function tick(ctx, box, checked) {
  box.checked = checked;
  box.dispatchEvent(new ctx.window.Event("change", { bubbles: true }));
  await flush(ctx.window);
}

describe("a theme chosen on one page holds on every page of this browser", () => {
  test("Light on the Settings page: TagTuner, Activity and TagPup open light; the phone's host opens dark", async (t) => {
    const jar = new CookieJar();
    const { ctx: tagpup, light } = await openSettings(jar, t);
    assert.equal(worn(tagpup), "dark", "no cookie is dark");

    assert.ok(light, "Settings has This browser's Light box");
    assert.equal(light.checked, false);
    await tick(tagpup, light, true);
    assert.equal(worn(tagpup), "light", "the page turns light at once");
    assert.equal(tagpup.server.calls.filter((c) => c.method === "POST").length, 0, "nothing of the library is written");
    assert.equal(tagpup.document.getElementById("btn-settings-save").disabled, true, "nothing to save");

    const [cookie] = jar.getCookiesSync("http://localhost/");
    assert.equal(cookie.value, "light");
    assert.equal(cookie.path, "/");
    assert.equal(cookie.sameSite, "strict");
    assert.ok(cookie.expiryTime() - Date.now() > 9 * 365 * 24 * 3600 * 1000, "kept for years, not the session");

    assert.equal(worn(await open("tagtuner", TAGTUNER, jar, t)), "light", "the other port shares the host's cookie");
    assert.equal(worn(await open("activity", ACTIVITY, jar, t)), "light");
    assert.equal(worn(await open("tagpup", TAGPUP, jar, t)), "light");
    const again = await openSettings(jar, t);
    assert.equal(worn(again.ctx), "light", "a reload keeps it");
    assert.equal(again.light.checked, true, "the box shows what the page wears");

    assert.equal(worn(await open("phone", PHONE, jar, t)), "dark", "another host keeps its own: none chosen there");
    assert.equal(worn(await open("phone", PHONE_ON_THIS_PC, jar, t)), "dark", "the phone's page is dark on this host too");
  });

  test("a tab already open keeps its look until it is loaded again; Light taken off is dark everywhere next", async (t) => {
    const jar = new CookieJar();
    const { ctx: first, light } = await openSettings(jar, t);
    const second = await open("tagtuner", TAGTUNER, jar, t);
    await tick(first, light, true);
    assert.equal(worn(second), "dark", "nothing listens: the open tab keeps its look");
    assert.equal(worn(await open("tagtuner", TAGTUNER, jar, t)), "light", "and wears the choice when loaded again");

    await tick(first, light, false);
    assert.equal(worn(first), "dark");
    assert.equal(worn(await open("activity", ACTIVITY, jar, t)), "dark");
  });

  test("no cookie, or any value but light, is dark", async (t) => {
    for (const value of [null, "dark", "Light", "blue", "", "light2"]) {
      const jar = new CookieJar();
      if (value !== null) jar.setCookieSync(`tagpup-theme=${value}; Path=/`, "http://localhost/");
      for (const [page, url] of [["tagpup", TAGPUP], ["tagtuner", TAGTUNER], ["activity", ACTIVITY]]) {
        assert.equal(worn(await open(page, url, jar, t)), "dark", `${page} with ${JSON.stringify(value)}`);
      }
    }
  });
});
