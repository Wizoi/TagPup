/**
 * Owner scenario: the owner opens TagPup's phone page (web/tagpup/mobile.html, docs/plans/phone-viewer.md) on a phone,
 * from the home-screen icon or a bookmark, and moves between its screens and libraries.
 *
 * - The icon's address names no library: the page goes to the one this browser opened last, while the server still
 *   lists it (web/common/library.js rememberedAndListed), and otherwise shows the list.
 * - A page on a library opens on Today (DECISIONS 2026-12-07, THE PHONE OPENS ON TODAY), the list of libraries under it.
 * - Each screen is a step in the browser's history, so the phone's Back goes up a screen (web/tagpup/mobile-screens.js).
 * - The top bar's title is the library pill (web/tagpup/mobile-library.js; docs/plans/workbench-first-slice.md, S6): it
 *   names the library, and a tap opens the list of libraries as a step; rapid taps open it once and read it once. The
 *   list offers no New library (making one needs a folder of the PC). A page reloaded on the list's step (left there
 *   by an older page's Libraries tab) opens the list.
 * - Another library is another page, /<name>/mobile.html (goToLibrary): nothing of the first is carried over or reset.
 * - A server replaced by a newer version while the page is open says so in the banner (web/common/api.js).
 * - A list that could not be read says so with Try again; a slow first reply never draws over a newer one
 *   (web/tagpup/mobile-library.js).
 *
 * - A phone (a finger for a pointer, no hover) opening a link to TagPup's desktop page -- at this PC's door or the
 *   remote one, the bare address, a view's, On This Day's -- goes to the phone's page of that library, at the view the
 *   link names (web/common/phone-early.js; owner, 2026-12-11). A computer, a laptop with a touch screen included, stays.
 * - The phone's Library screen has a small "Desktop view" link at its foot: the desktop page then opens, and keeps
 *   opening, on this phone, with a small "Mobile view" link at its foot that forgets the choice.
 *
 * jsdom does not navigate: a page that goes to another library records "Not implemented: navigation" in its console,
 * and the address it goes to is libraryAddress's (scenario-switching-library-from-the-pill.test.mjs does the same).
 */
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { CookieJar } from "jsdom";
import { loadApp, FakeServer, flush, click, closeAllApps, pageExports, testClock } from "./harness.mjs";
import { pill } from "./phone-page.mjs";

beforeEach((t) => testClock(t));   // the page's timers run when a test advances them

const LIBRARIES = ["alpha", "beta"];

const navigated = (consoleErrors) =>
  consoleErrors.some((e) => /navigation/i.test(e && e.message ? e.message : String(e)));

const el = (ctx, id) => ctx.document.getElementById(id);

const screen = (ctx, name) => ctx.document.querySelector(`[data-screen="${name}"]`);

const shown = (ctx) =>
  [...ctx.document.querySelectorAll("[data-screen]")].filter((s) => !s.classList.contains("hidden")).map((s) => s.dataset.screen);

const choices = (ctx) => [...el(ctx, "library-list").querySelectorAll(".library-choice")].map((b) => b.textContent);

const remember = (name) => (window) => window.localStorage.setItem("tagpup.library", name);

/** What the pill says, and whether it is turned up over the list. */
const pillSays = (ctx) => [el(ctx, "bar-library-name").textContent, pill(ctx).getAttribute("aria-expanded")];

const listAsked = (server) => server.urls().filter((u) => u.includes("/api/databases")).length;

/** Back, as the phone's gesture: the history steps back and the page hears popstate (jsdom fires it a task later). */
async function back(ctx) {
  ctx.window.history.back();
  await flush(ctx.window);
}

afterEach(() => closeAllApps());

describe("opening the phone page", () => {
  test("an address naming no library opens the one this browser opened last, while the server lists it", async (t) => {
    const server = new FakeServer().on("/api/databases", { databases: LIBRARIES });
    const ctx = await loadApp("phone", { t, server, url: "http://localhost:8090/mobile.html", before: remember("beta") });

    assert.ok(navigated(ctx.consoleErrors), "the page goes to the remembered library");
    assert.equal(pageExports(ctx.window, "web/common/library.js").libraryAddress("beta"), "/beta/mobile.html");
    assert.equal(ctx.window.localStorage.getItem("tagpup.library"), "beta", "still remembered");
    assert.deepEqual(choices(ctx), [], "no list is drawn over a page that is leaving");
  });

  test("a remembered library the server no longer lists is forgotten, and the list is shown", async (t) => {
    const server = new FakeServer().on("/api/databases", { databases: LIBRARIES });
    const ctx = await loadApp("phone", { t, server, url: "http://localhost:8090/mobile.html", before: remember("gone") });

    assert.ok(!navigated(ctx.consoleErrors));
    assert.deepEqual(shown(ctx), ["library"]);
    assert.deepEqual(choices(ctx), LIBRARIES);
    assert.deepEqual(pillSays(ctx), ["Choose a library", "true"]);
    assert.equal(ctx.window.localStorage.getItem("tagpup.library"), null);
  });

  test("Back goes up a screen, and the bar's Back does the same", async (t) => {
    const server = new FakeServer().on("/api/databases", { databases: LIBRARIES });
    const ctx = await loadApp("phone", { t, server, url: "http://localhost:8090/alpha/mobile.html" });
    const first = ctx.window.history.length;

    assert.deepEqual(shown(ctx), ["today"]);
    assert.ok(el(ctx, "bar-back").classList.contains("hidden"), "no Back on the first screen");

    click(ctx.window, pill(ctx));
    await flush(ctx.window);
    assert.deepEqual(shown(ctx), ["library"]);
    assert.equal(ctx.window.history.length, first + 1, "the screen is a step in history");
    assert.deepEqual(pillSays(ctx), ["alpha", "true"], "the pill still names the library, turned up over its list");
    assert.ok(!el(ctx, "bar-back").classList.contains("hidden"));

    await back(ctx);
    assert.deepEqual(shown(ctx), ["today"], "the phone's Back goes up a screen, not off the page");
    assert.deepEqual(pillSays(ctx), ["alpha", "false"]);
    assert.ok(!navigated(ctx.consoleErrors));

    click(ctx.window, pill(ctx));
    await flush(ctx.window);
    click(ctx.window, el(ctx, "bar-back"));
    await flush(ctx.window);
    assert.deepEqual(shown(ctx), ["today"], "the bar's Back too");

    click(ctx.window, pill(ctx));
    await flush(ctx.window);
    const current = el(ctx, "library-list").querySelector(".library-choice.current");
    assert.equal(current.textContent, "alpha");
    click(ctx.window, current);
    await flush(ctx.window);
    assert.deepEqual(shown(ctx), ["today"], "the library already open goes back to it");
    assert.ok(!navigated(ctx.consoleErrors));
  });

  test("rapid taps on the pill open the list once and read it once; it offers no New library", async (t) => {
    const server = new FakeServer().on("/api/databases", { databases: LIBRARIES });
    const ctx = await loadApp("phone", { t, server, url: "http://localhost:8090/alpha/mobile.html" });
    const first = ctx.window.history.length;
    assert.equal(listAsked(server), 0, "nothing read until the list is opened");

    for (let i = 0; i < 3; i += 1) click(ctx.window, pill(ctx));
    await flush(ctx.window);

    assert.deepEqual(shown(ctx), ["library"]);
    assert.equal(ctx.window.history.length, first + 1, "one step");
    assert.equal(listAsked(server), 1, "one read");
    assert.deepEqual(choices(ctx), LIBRARIES);
    assert.doesNotMatch(screen(ctx, "library").textContent, /new library/i, "a library is made on the PC");

    await back(ctx);
    assert.deepEqual(shown(ctx), ["today"]);
    assert.deepEqual(pillSays(ctx), ["alpha", "false"]);
  });

  test("a page reloaded on the list's step, as an older page's Libraries tab left it, opens the list", async (t) => {
    const server = new FakeServer().on("/api/databases", { databases: LIBRARIES });
    const ctx = await loadApp("phone", {
      t, server, url: "http://localhost:8090/alpha/mobile.html",
      before: (window) => window.history.replaceState({ screen: "library", place: null }, ""),
    });

    assert.deepEqual(shown(ctx), ["library"]);
    assert.deepEqual(pillSays(ctx), ["alpha", "true"]);
    assert.deepEqual(choices(ctx), LIBRARIES);
    assert.ok(!el(ctx, "tabs").classList.contains("hidden"), "the tabs under it, none lit");
    assert.equal(ctx.document.querySelector("#tabs [aria-current]"), null);
    assert.ok(!navigated(ctx.consoleErrors));
  });

  test("choosing another library opens the phone's page on it", async (t) => {
    const server = new FakeServer().on("/api/databases", { databases: LIBRARIES });
    const ctx = await loadApp("phone", { t, server, url: "http://localhost:8090/alpha/mobile.html" });

    click(ctx.window, pill(ctx));
    await flush(ctx.window);
    const other = [...el(ctx, "library-list").querySelectorAll(".library-choice")].find((b) => b.textContent === "beta");
    assert.ok(other && !other.classList.contains("current"));
    assert.ok(!navigated(ctx.consoleErrors));

    click(ctx.window, other);
    await flush(ctx.window);
    assert.ok(navigated(ctx.consoleErrors), "another library is another page");
    assert.equal(pageExports(ctx.window, "web/common/library.js").libraryAddress("beta"), "/beta/mobile.html",
      "the phone's page, not the desktop's");
  });

  test("a server updated while the page is open says so in the banner", async (t) => {
    const server = new FakeServer()
      .on("/api/databases", { databases: LIBRARIES }, { headers: { "X-TagPup-Version": "1.0.0" } });
    const ctx = await loadApp("phone", { t, server, url: "http://localhost:8090/alpha/mobile.html" });

    click(ctx.window, pill(ctx));
    await flush(ctx.window);
    assert.deepEqual(choices(ctx), LIBRARIES);
    assert.ok(el(ctx, "roots-banner").classList.contains("hidden"), "the first version seen is no update");

    await back(ctx);
    server.first("/api/databases", { databases: LIBRARIES }, { headers: { "X-TagPup-Version": "1.1.0" } });
    click(ctx.window, pill(ctx));
    await flush(ctx.window);

    assert.equal(server.urls().filter((u) => u.includes("/api/databases")).length, 2, "the list is asked each time it is shown");
    const banner = el(ctx, "roots-banner");
    assert.ok(!banner.classList.contains("hidden"));
    assert.match(banner.textContent, /TagPup was updated while this page was open/);
    assert.match(banner.textContent, /1\.1\.0/);
  });

  test("a list that could not be read says so, and Try again reads it again", async (t) => {
    const server = new FakeServer().on("/api/databases", { error: "the server could not list them" }, { status: 500 });
    const ctx = await loadApp("phone", { t, server, url: "http://localhost:8090/mobile.html" });

    assert.deepEqual(shown(ctx), ["library"]);
    assert.deepEqual(choices(ctx), []);
    const problem = el(ctx, "library-problem");
    assert.ok(!problem.classList.contains("hidden"));
    assert.match(problem.textContent, /Could not load the libraries/);
    assert.equal(server.urls().filter((u) => u.includes("/api/databases")).length, 1);

    server.first("/api/databases", { databases: LIBRARIES });
    click(ctx.window, el(ctx, "library-retry"));
    await flush(ctx.window);

    assert.equal(server.urls().filter((u) => u.includes("/api/databases")).length, 2, "Try again asks once more");
    assert.ok(problem.classList.contains("hidden"));
    assert.deepEqual(choices(ctx), LIBRARIES);
  });

  test("a slow first reply does not draw over a newer one", async (t) => {
    const held = [];
    let asked = 0;
    const server = new FakeServer().on("/api/databases", () => {
      asked += 1;
      if (asked === 1) return new Promise((resolve) => held.push(resolve));
      return { databases: [...LIBRARIES, "gamma"] };
    });
    const ctx = await loadApp("phone", { t, server, url: "http://localhost:8090/alpha/mobile.html" });

    click(ctx.window, pill(ctx));
    await flush(ctx.window);
    assert.equal(held.length, 1, "the first ask is still out");
    await back(ctx);
    click(ctx.window, pill(ctx));
    await flush(ctx.window);
    assert.deepEqual(choices(ctx), [...LIBRARIES, "gamma"]);

    held[0]({ databases: ["alpha"] });
    await flush(ctx.window);
    assert.deepEqual(choices(ctx), [...LIBRARIES, "gamma"], "the older reply is dropped");
    assert.ok(screen(ctx, "library") && !screen(ctx, "library").classList.contains("hidden"));
  });
});

/** A phone's browser: its main pointer is a finger and cannot hover. Reduced motion and the rest match nothing. */
const PHONE = "(hover: none) and (pointer: coarse)";
const aPhone = (window) => { window.matchMedia = (query) => ({ matches: query === PHONE, media: query }); };

/** What TagPup's desktop page asks at start, answered enough to start. */
function desktopServer() {
  return new FakeServer()
    .on("/api/apps", { this: "tagpup", apps: {} })
    .on("/api/databases", { databases: LIBRARIES })
    .on("/api/taxonomy/tree", [])
    .on("/api/settings", { library: "alpha", stamped: true, groups: [] });
}

const openDesktop = (url, t, options = {}) => loadApp("tagpup", { t, url, server: desktopServer(), ...options });

const sentAway = (ctx) => navigated(ctx.consoleErrors) && ctx.document.documentElement.style.visibility === "hidden";

const chosen = (jar, url) => jar.getCookiesSync(url).filter((c) => c.key === "tagpup-view").map((c) => c.value);

describe("a phone opening a link to the desktop page", () => {
  test("goes to the phone's page of that library, at the view the link names, at either door", async (t) => {
    for (const [url, phone] of [
      ["http://localhost:8090/alpha/", "/alpha/mobile.html"],
      ["http://localhost:8090/alpha/index.html#today", "/alpha/mobile.html"],
      ["https://desktop-pc.example-tailnet.ts.net:8443/alpha/?view=keyword&value=Trips%2FBeach&order=newest&path=D%3A%2Fx",
        "/alpha/mobile.html?view=keyword&value=Trips%2FBeach&order=newest"],
    ]) {
      const ctx = await openDesktop(url, t, { before: aPhone });
      assert.ok(sentAway(ctx), `${url}: sent away, nothing of the page shown`);
      assert.equal(ctx.window.tagpupPhone.address(), phone, url);
    }
  });

  test("the view's parameters are the library's own", async (t) => {
    const ctx = await openDesktop("http://localhost:8090/alpha/", t);
    assert.equal(JSON.stringify(ctx.window.tagpupPhone.VIEW_PARAMS), JSON.stringify(pageExports(ctx.window, "web/common/library.js").VIEW_PARAMS));
  });

  test("a computer, a laptop with a touch screen included, stays on the desktop page", async (t) => {
    const touchLaptop = (window) => {
      window.matchMedia = (query) => ({ matches: query === "(pointer: coarse)" || query === "(any-pointer: coarse)", media: query });
    };
    for (const before of [undefined, touchLaptop]) {
      const ctx = await openDesktop("http://localhost:8090/alpha/", t, { before });
      assert.ok(!navigated(ctx.consoleErrors));
      assert.equal(ctx.document.documentElement.style.visibility, "");
      assert.equal(el(ctx, "phone-view-link"), null, "no Mobile view link on a computer");
    }
  });

  test("Desktop view is remembered on this phone, and Mobile view forgets it", async (t) => {
    const jar = new CookieJar();
    const phonePage = await loadApp("phone", { t, url: "https://desktop-pc.example-tailnet.ts.net:8443/alpha/mobile.html",
      server: new FakeServer().on("/api/databases", { databases: LIBRARIES }), cookieJar: jar, before: aPhone });
    const link = el(phonePage, "desktop-view");
    assert.ok(link && link.closest('[data-screen="browse"]'), "at the foot of the Library screen");
    const desktop = new URL(link.getAttribute("href"), phonePage.window.location.href).href;
    assert.equal(desktop, "https://desktop-pc.example-tailnet.ts.net:8443/alpha/?desktop=1");

    const first = await openDesktop(desktop, t, { before: aPhone, cookieJar: jar });
    assert.ok(!navigated(first.consoleErrors), "the desktop page, as asked");
    assert.equal(first.window.location.search, "", "the choice is kept, not left in the address");
    assert.deepEqual(chosen(jar, desktop), ["desktop"]);

    const again = await openDesktop("https://desktop-pc.example-tailnet.ts.net:8443/alpha/", t, { before: aPhone, cookieJar: jar });
    assert.ok(!navigated(again.consoleErrors), "remembered: a link opens the desktop page again");
    const back = el(again, "phone-view-link");
    assert.ok(back, "a Mobile view link");
    assert.equal(back.getAttribute("href"), "/alpha/mobile.html");
    click(again.window, back);
    assert.deepEqual(chosen(jar, desktop), [], "Mobile view forgets the choice");

    const after = await openDesktop("https://desktop-pc.example-tailnet.ts.net:8443/alpha/", t, { before: aPhone, cookieJar: jar });
    assert.ok(sentAway(after), "the next link opens the phone's page");
  });
});
