/**
 * Opening a library's workbench page, the page's half (I20; web/workbench/; docs/plans/workbench-cut-3-the-rail.md,
 * cut 3b): the header names the library the address names and every request goes under it; the view is the one the
 * hash names, Back and a link change it, a hash naming nothing says so; another library chosen in the pill is the same
 * view of that library's workbench page; a server updated while the page is open says so in the banner. The server's
 * half is tests/test_workbench_routes.py.
 */
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, pageExports, fromThePill } from "./harness.mjs";

const AT = "http://localhost:8090/meadow/workbench/";

/** A view as a page module would give it, which says where it was shown and asks the library once. */
function aView(window, title, said) {
  return {
    title,
    show(main) {
      said.push(title);
      main.append(window.document.createTextNode(title + " of the library"));
      pageExports(window, "web/common/api.js").api.json("/api/settings");
    },
  };
}

async function hash(window, to) {
  window.location.hash = to;
  await flush(window);
}

describe("Opening a library's workbench page", () => {
  test("the header names the library of the address, and every request goes under it", async (t) => {
    const server = new FakeServer();
    const { window, document } = await loadApp("workbench", { t, server, url: AT });
    assert.equal(document.querySelector(".chrome-name").textContent, "Library");
    assert.equal(document.querySelector(".chrome-pill-name").textContent, "meadow");
    assert.equal(document.title, "TagPup - Admin", "an address with no view is the first view's");
    assert.equal(window.location.hash, "#admin");
    const asked = server.urls();
    assert.ok(asked.length > 0, "the page asked nothing; this checks nothing");
    assert.deepEqual(asked.filter((url) => !url.startsWith("/meadow/api/") && !url.startsWith("/api/activity/")), []);
  });

  test("the hash chooses the view, a change of it (a link, Back) another; a hash naming nothing says so", async (t) => {
    const said = [];
    const server = new FakeServer().on("/api/settings", { settings: [] });
    const { window, document } = await loadApp("workbench", { t, server, url: AT + "#tags" });
    const { VIEWS, showView } = pageExports(window, "web/workbench/views.js");
    const { state } = pageExports(window, "web/workbench/state.js");
    for (const name of Object.keys(VIEWS)) delete VIEWS[name];   // the page's own views give way to these two
    VIEWS.admin = aView(window, "Admin", said);
    VIEWS.tags = aView(window, "Tags", said);
    showView();   // as the page does at its start, once its views are there

    assert.deepEqual([said, state.view, document.title], [["Tags"], "tags", "TagPup - Tags"]);
    await hash(window, "#admin");
    assert.equal(document.getElementById("view").textContent, "Admin of the library");
    await hash(window, "#admin/people?x=/y");
    assert.equal(state.view, "admin", "a view is known by its address's first part");
    await hash(window, "");
    assert.deepEqual(said, ["Tags", "Admin", "Admin", "Admin"], "no hash is the first view's");
    assert.equal(window.location.hash, "#admin");
    for (const nothing of ["#nothing", "#constructor", "#__proto__", "#%E0"]) {
      await hash(window, nothing);
      assert.equal(state.view, "", nothing);
      assert.match(document.getElementById("view").textContent, /^This page has nothing called “.+”\.$/, nothing);
    }
    assert.equal(document.title, "TagPup - Library");
    assert.deepEqual(server.urlsStartingWith("/meadow/api/settings").length, 4, "each view shown asked its library");
  });

  test("another library chosen in the pill is the same view of that library's workbench page", async (t) => {
    const server = new FakeServer().on("/api/databases", { databases: ["harbour", "meadow"] });
    const ctx = await loadApp("workbench", { t, server, url: AT + "#history?x" });
    const navigations = () => ctx.consoleErrors.filter((e) => /navigation/i.test(e && e.message ? e.message : String(e)));
    const { libraryAddress } = pageExports(ctx.window, "web/common/library.js");
    assert.equal(libraryAddress("harbour"), "/harbour/workbench/#admin/activity/changes?x");
    await fromThePill(ctx, "harbour");
    assert.equal(navigations().length, 1, "the pill's choice left the page once");
    // The apps' own pages and the phone's keep what they had: the page, its folder (?path) and no view of the library.
    ctx.window.history.replaceState(null, "", "/meadow/mobile.html?path=D%3A%5CRun&view=keyword");
    assert.equal(libraryAddress("harbour"), "/harbour/mobile.html?path=D%3A%5CRun");
    ctx.window.history.replaceState(null, "", "/meadow/");
    assert.equal(libraryAddress("harbour"), "/harbour/");
    ctx.window.history.replaceState(null, "", "/");
    assert.equal(libraryAddress("harbour"), "/harbour/");
  });

  test("a server updated while the page is open says so in the banner", async (t) => {
    const said = [];
    const server = new FakeServer().on("/api/activity/now", { libraries: [] }, { headers: { "X-TagPup-Version": "1.0.0" } });
    const { window, document } = await loadApp("workbench", { t, server, url: AT + "#tags" });
    assert.ok(document.getElementById("roots-banner").classList.contains("hidden"), "the first version seen is no update");

    server.first("/api/settings", { settings: [] }, { headers: { "X-TagPup-Version": "1.1.0" } });
    pageExports(window, "web/workbench/views.js").VIEWS.tags = aView(window, "Tags", said);
    await hash(window, "#other");
    await hash(window, "#tags");
    const banner = document.getElementById("roots-banner");
    assert.ok(!banner.classList.contains("hidden"));
    assert.match(banner.textContent, /TagPup was updated while this page was open/);
  });
});
