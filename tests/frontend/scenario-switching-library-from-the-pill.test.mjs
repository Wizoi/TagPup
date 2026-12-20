/**
 * Owner scenario: switching library from the header's pill (web/common/chrome.js; docs/plans/workbench-first-slice.md,
 * S3). The pill names the library the page works in and is the one place a desktop page chooses one: its list is the
 * page's own (#909, #782: a native list drew a blank block under its last option that no style reaches), the libraries
 * by name and "New library...". Rapid clicks open one list and one read; a read that fails says so with Try again and
 * goes nowhere; asked while the server is updating it waits through api.js and then shows; two choices before the page
 * leaves make one navigation, to the last; a page with no library opens the list asking, and a remembered library no
 * longer listed is forgotten (#100). New library... with a folder open asks the folder's question before its dialog
 * opens: No makes nothing (#3948). New library... is the admin's, this PC's and the admin's signed in at the private door
 * (DECISIONS 2026-12-20): a person of any other role there is not offered it, at a library's address or at none (the
 * server refuses it them: tests/test_the_remote_door.py). Status is every library's: its header has no pill, and it stays in sight as the page
 * scrolls (#3947). Fictional library names only.
 */
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, click, closeAllApps, answer, fromThePill, answerDialogs } from "./harness.mjs";
import { withStylesheets } from "./tab-order.mjs";

afterEach(() => closeAllApps());

const NAMES = ["alder-park", "birch-lane", "cedar-yard", "dune-field"];

function server(databases = () => ({ databases: NAMES }), me = null) {
  const made = new FakeServer();
  if (me) made.on("/api/me", me);
  return made
    .on("/api/databases", databases)
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", []);
}

const navigations = (ctx) => ctx.consoleErrors.filter((e) => /navigation/i.test(e && e.message ? e.message : String(e))).length;

async function open(app, t, { url = "http://localhost:8090/birch-lane/", databases, me } = {}) {
  const ctx = await loadApp(app, { t, url, server: server(databases, me) });
  const { document } = ctx;
  ctx.button = document.querySelector("#chrome .chrome-pill-button");
  ctx.list = document.getElementById("chrome-libraries");
  ctx.key = (key, target = document.activeElement) =>
    target.dispatchEvent(new ctx.window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
  ctx.shown = () => ctx.button.getAttribute("aria-expanded") === "true";
  ctx.rows = () => [...ctx.list.children].map((li) => li.textContent);
  ctx.reads = () => ctx.server.urls().filter((u) => u.includes("/api/databases")).length;
  ctx.activeName = () => document.getElementById(ctx.list.getAttribute("aria-activedescendant")).textContent;
  ctx.note = () => document.querySelector("#chrome .chrome-pill-note").textContent;
  return ctx;
}

for (const app of ["tagpup", "faces"]) {
  describe(`${app}: the library pill`, () => {
    for (const [where, url] of [["a library's address", "http://localhost:8090/birch-lane/"], ["no library's", "http://localhost:8090/"]]) {
      test(`at the remote door New library is offered the admin and not a contributor, at ${where}`, async (t) => {
        const admin = { success: true, this_pc: false, display_name: "Wren Holloway", role: "admin", can: ["view", "contribute", "admin"] };
        const offered = await open(app, t, { url, me: admin });
        if (!offered.shown()) click(offered.window, offered.button);
        await flush(offered.window, 4);
        assert.deepEqual(offered.rows(), [...NAMES, "New library..."]);
        const me = { ...admin, role: "contributor", can: ["view", "contribute"] };
        const ctx = await open(app, t, { url, me });
        if (!ctx.shown()) click(ctx.window, ctx.button);
        await flush(ctx.window, 4);
        assert.deepEqual(ctx.rows(), NAMES);
        for (const key of ["End", "ArrowDown", "Enter"]) ctx.key(key);
        await flush(ctx.window, 4);
        assert.equal(ctx.server.urls().filter((u) => u.includes("/api/databases/create")).length, 0);
        assert.equal(ctx.document.getElementById("new-library-modal")?.classList.contains("hidden") ?? true, true,
          "the New library dialog opened for a contributor");
      });
    }

    test("names the library from the address; rapid clicks open one list and read it once", async (t) => {
      const ctx = await open(app, t);
      assert.equal(ctx.button.textContent.includes("birch-lane"), true);
      assert.equal(ctx.reads(), 0, "the list was read before anyone opened it");
      click(ctx.window, ctx.button);
      click(ctx.window, ctx.button);
      click(ctx.window, ctx.button);
      await flush(ctx.window, 4);
      assert.equal(ctx.shown(), true);
      assert.equal(ctx.reads(), 1);
      assert.deepEqual(ctx.rows(), [...NAMES, "New library..."], "names only, then New library");
      assert.equal(ctx.list.querySelector("[aria-selected=true]").textContent, "birch-lane");
      assert.equal(ctx.activeName(), "birch-lane");
      click(ctx.window, ctx.button);
      click(ctx.window, ctx.button);
      await flush(ctx.window, 2);
      assert.equal(ctx.reads(), 1, "the list was read again");
    });

    test("the keys move and choose; Escape and a click outside close without going anywhere", async (t) => {
      const ctx = await open(app, t);
      ctx.button.focus();
      ctx.key("ArrowDown", ctx.button);
      await flush(ctx.window, 4);
      assert.equal(ctx.document.activeElement, ctx.list);
      ctx.key("ArrowDown");
      assert.equal(ctx.activeName(), "cedar-yard");
      ctx.key("End");
      assert.equal(ctx.activeName(), "New library...");
      ctx.key("Home");
      assert.equal(ctx.activeName(), "alder-park");
      ctx.key("d");
      assert.equal(ctx.activeName(), "dune-field");
      ctx.key("Escape");
      assert.equal(ctx.shown(), false);
      assert.equal(ctx.document.activeElement, ctx.button);
      click(ctx.window, ctx.button);
      ctx.document.body.dispatchEvent(new ctx.window.MouseEvent("mousedown", { bubbles: true }));
      assert.equal(ctx.shown(), false);
      click(ctx.window, ctx.button);
      click(ctx.window, ctx.list.children[1]);
      await flush(ctx.window);
      assert.equal(navigations(ctx), 0, "closing the list, or choosing this library, went somewhere");
      click(ctx.window, ctx.button);
      ctx.key("ArrowDown");
      ctx.key("Enter");
      await flush(ctx.window);
      assert.equal(navigations(ctx), 1, "Enter did not go to the library");
    });

    test("a read that fails says so with Try again and goes nowhere; Try again reads", async (t) => {
      let fail = true;
      const ctx = await open(app, t, {
        databases: () => (fail ? answer(500, { error: "busy" }) : { databases: NAMES }),
      });
      click(ctx.window, ctx.button);
      await flush(ctx.window, 4);
      assert.equal(ctx.note(), "Could not list the libraries.");
      assert.deepEqual(ctx.rows(), ["New library..."]);
      fail = false;
      click(ctx.window, ctx.document.querySelector("#chrome .chrome-pill-retry"));
      await flush(ctx.window, 4);
      assert.equal(ctx.note(), "");
      assert.deepEqual(ctx.rows(), [...NAMES, "New library..."]);
      assert.equal(navigations(ctx), 0);
    });

    test("by keyboard: Tab from a list that could not be read goes to Try again, which reads with the list open (#3950)", async (t) => {
      let fail = true;
      const ctx = await open(app, t, {
        databases: () => (fail ? answer(500, { error: "busy" }) : { databases: NAMES }),
      });
      ctx.button.focus();
      ctx.key("ArrowDown", ctx.button);
      await flush(ctx.window, 4);
      assert.equal(ctx.note(), "Could not list the libraries.");
      const retry = ctx.document.querySelector("#chrome .chrome-pill-retry");
      ctx.key("Tab");
      assert.equal(ctx.document.activeElement, retry, "Tab closed the list before Try again");
      assert.equal(ctx.shown(), true);
      fail = false;
      click(ctx.window, retry);   // Enter or Space on a button
      await flush(ctx.window, 4);
      assert.deepEqual(ctx.rows(), [...NAMES, "New library..."]);
      assert.equal(ctx.document.activeElement, ctx.list, "the focus was left on a hidden button");
      ctx.key("Tab");
      assert.equal(ctx.shown(), false, "with the list read, Tab leaves it");
    });

    test("asked while the server is updating, the list waits through api.js and then shows", async (t) => {
      let refused = 0;
      const updating = () => (refused++ === 0 ? answer(503, {}) : { databases: NAMES });
      const ctx = await loadApp(app, { t, url: "http://localhost:8090/birch-lane/",
        server: server(updating).first("/api/databases", updating, { headers: { "X-TagPup-Updating": "1", "Retry-After": "0" } }) });
      click(ctx.window, ctx.document.querySelector("#chrome .chrome-pill-button"));
      for (let i = 0; i < 40 && refused < 2; i++) await flush(ctx.window, 2);
      await flush(ctx.window, 4);
      assert.deepEqual([...ctx.document.getElementById("chrome-libraries").children].map((li) => li.textContent),
        [...NAMES, "New library..."]);
    });

    test("two choices before the page leaves make one navigation", async (t) => {
      const ctx = await open(app, t);
      await fromThePill(ctx, "cedar-yard");
      await fromThePill(ctx, "dune-field");
      assert.equal(navigations(ctx), 1);
    });
  });
}

describe("tagpup: another library with a folder open", () => {
  test("asks once; no leaves everything as it was, yes closes the folder and goes without it", async (t) => {
    const { openFolder, photoRecord, pageExports } = await import("./harness.mjs");
    const ctx = await open("tagpup", t);
    ctx.server.on("/api/folder/scan", [photoRecord({ filename: "a.jpg" })]);
    await openFolder(ctx, "D:/Pictures/Regatta");
    const asked = [];
    ctx.answer = false;
    answerDialogs(ctx, (question) => { asked.push(question.message); return ctx.answer; });
    await fromThePill(ctx, "cedar-yard");
    assert.equal(asked.length, 1);
    assert.equal(navigations(ctx), 0);
    const { state } = pageExports(ctx.window, "web/tagpup/state.js");
    assert.equal(state.scannedFolder, "D:/Pictures/Regatta");
    ctx.answer = true;
    await fromThePill(ctx, "cedar-yard");
    assert.equal(asked.length, 2, "a second question was asked");
    assert.equal(state.scannedFolder, null);
    assert.ok(!ctx.window.location.search.includes("path="), "the folder would go with the switch");
    assert.equal(navigations(ctx), 1);
  });

  test("New library... asks before its dialog opens: no makes nothing, yes makes it and goes there (#3948)", async (t) => {
    const { openFolder, photoRecord, pageExports } = await import("./harness.mjs");
    const ctx = await open("tagpup", t);
    ctx.server.on("/api/folder/scan", [photoRecord({ filename: "a.jpg" })]);
    ctx.server.first("/api/databases/create", { success: true, db_name: "elm-court" });
    await openFolder(ctx, "D:/Pictures/Regatta");
    const { state } = pageExports(ctx.window, "web/tagpup/state.js");
    const dialogShown = () => {
      const modal = ctx.document.getElementById("new-library-modal");
      return !!modal && !modal.classList.contains("hidden");
    };
    const created = () => ctx.server.urls().filter((u) => u.includes("/api/databases/create")).length;
    const mark = () => ctx.window.sessionStorage.getItem("tagpup.new-library");
    const asked = [];
    ctx.answer = false;
    answerDialogs(ctx, (question) => { asked.push(question.message); return ctx.answer; });
    await fromThePill(ctx, "New library...");
    assert.equal(asked.length, 1, "the folder's question was not asked first");
    assert.equal(dialogShown(), false, "the dialog opened though the owner stayed");
    assert.equal(created(), 0);
    assert.equal(mark(), null);
    assert.equal(state.scannedFolder, "D:/Pictures/Regatta");

    ctx.answer = true;
    await fromThePill(ctx, "New library...");
    assert.equal(asked.length, 2);
    assert.equal(dialogShown(), true);
    assert.equal(state.scannedFolder, null, "the folder was not closed");
    const name = ctx.document.querySelector("#new-library-modal input");
    name.value = "elm-court";
    click(ctx.window, [...ctx.document.querySelectorAll("#new-library-modal button")].find((b) => b.textContent === "Create"));
    await flush(ctx.window, 4);
    assert.equal(created(), 1);
    assert.equal(asked.length, 2, "asked again once the library was made");
    assert.deepEqual(JSON.parse(mark()), { library: "elm-court", folder: "" });
    assert.equal(navigations(ctx), 1, "the page did not go to the library made");
  });
});

describe("the mark", () => {
  // One dog tag on every page (docs/plans/workbench-cut-1-tree-lists-the-disk.md, 1-1): the same picture, addressed
  // beside the other common files, at a size of its own so the header does not move while it loads.
  for (const [app, url] of [["tagpup", "birch-lane"], ["faces", "birch-lane"], ["activity", "activity"]]) {
    test(`${app}: the header wears the dog tag picture, named for nobody`, async (t) => {
      const ctx = await loadApp(app, { t, url: `http://localhost:8090/${url}/`, server: server() });
      const image = ctx.document.querySelector("#chrome .chrome-mark img");
      assert.ok(image, "no picture in the mark");
      assert.equal(image.getAttribute("src"), "common/icons/tagpup-mark.png");
      assert.equal(image.getAttribute("alt"), "");
      assert.equal(ctx.document.querySelector("#chrome .chrome-mark svg"), null);
    });
  }
});

describe("Status", () => {
  test("wears the header without a pill, under its own name", async (t) => {
    const ctx = await loadApp("activity", { t, url: "http://localhost:8090/activity/" });
    assert.equal(ctx.document.querySelector("#chrome .chrome-name").textContent, "Status");
    assert.equal(ctx.document.querySelector("#chrome .chrome-pill"), null);
    assert.ok(ctx.document.querySelector("#chrome .chrome-page nav"), "the page's own sections left the header");
    assert.equal(ctx.document.title, "TagPup - Status");
  });

  // Status scrolls the document; TagPup and the Faces page scroll panes inside a shell that fills the window, where a sticky
  // header sits where it would anyway. One rule, chrome.css's, for all three (#3947: Status's own lost to it).
  for (const [app, dir] of [["activity", "activity"], ["tagpup", "tagpup"], ["faces", "faces"]]) {
    test(`${app}: the header stays at the top as the page scrolls, and grows to hold what wraps (#3947, #3949)`, async (t) => {
      const ctx = await loadApp(app, { t, url: `http://localhost:8090/${{ activity: "activity/", tagpup: "birch-lane/", faces: "birch-lane/faces/" }[app]}`,
        server: server(), before: withStylesheets(dir) });
      const style = ctx.window.getComputedStyle(ctx.document.getElementById("chrome"));
      assert.equal(style.position, "sticky");
      assert.match(style.top, /^0(px)?$/);
      // 44 px at the least, never exactly: Status's sections wrap on a phone and ran out of a fixed one (#3949).
      assert.equal(style.minHeight, "44px");
      assert.notEqual(style.height, "44px");
    });
  }
});
