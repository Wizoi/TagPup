/**
 * Which library a page opens, when its URL names none (docs/findings.md, #100).
 *
 * The server kept "the library chosen last" in config.ini and wrote that file on every
 * choice; a bare URL was sent to it. Now the browser remembers, and a bare URL goes to
 * the library it opened last -- if that library is still there -- or shows the picker
 * empty and asks. Until one is chosen, the page asks the server about libraries and
 * nothing else: every other route needs a library.
 */
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadApp, FakeServer, flush, fromThePill } from "./harness.mjs";

const LIBRARY_KEY = "tagpup.library";

const libraries = (names) =>
  new FakeServer()
    .on("/api/databases", { databases: names })
    .on("/api/tags", [])
    .on("/api/people", [])
    .on("/api/taxonomy/tree", []);

const remember = (name) => (window) => window.localStorage.setItem(LIBRARY_KEY, name);

/** jsdom cannot navigate; it reports the attempt instead, which is what is asserted. */
const navigated = (consoleErrors) =>
  consoleErrors.some((e) => /navigation/i.test(e && e.message ? e.message : String(e)));

for (const app of ["tagpup", "faces"]) {
  describe(`${app}: the library the browser remembers`, () => {
    test("the library in the URL is remembered", async (t) => {
      const { window } = await loadApp(app, {
        t, url: "http://localhost:8090/ridge-track/", server: libraries(["ridge-track", "photo_index"]),
      });
      assert.equal(window.localStorage.getItem(LIBRARY_KEY), "ridge-track");
    });

    test("a bare URL goes to the remembered library", async (t) => {
      const { consoleErrors } = await loadApp(app, {
        t, url: "http://localhost:8090/", server: libraries(["ridge-track", "photo_index"]),
        before: remember("ridge-track"),
      });
      assert.ok(navigated(consoleErrors), "the page did not navigate to the remembered library");
    });

    test("a remembered library that is gone is forgotten, and the pill's list opens asking", async (t) => {
      const { window, document, consoleErrors } = await loadApp(app, {
        t, url: "http://localhost:8090/", server: libraries(["photo_index"]),
        before: remember("gone"),
      });
      await flush(window);
      assert.ok(!navigated(consoleErrors), "the page navigated to a library that is not there");
      assert.equal(window.localStorage.getItem(LIBRARY_KEY), null);
      assert.match(document.querySelector(".chrome-pill-button").textContent, /Choose a library/);
      assert.equal(document.querySelector(".chrome-pill-button").getAttribute("aria-expanded"), "true");
      assert.deepEqual([...document.querySelectorAll("#chrome-libraries [role=option]")].map((o) => o.textContent),
        ["photo_index", "New library..."]);
    });

    test("with no library, the page asks the server about libraries only", async (t) => {
      // And what a new one may be called (/api/rules), every library's, and what the person may do (/api/me:
      // New library is this PC's), and what waits for an admin,
      // whatever library it is of (the rail's Admin).
      const { server } = await loadApp(app, {
        t, url: "http://localhost:8090/", server: libraries(["photo_index"]),
      });
      const asked = server.urls().filter((u) => u.includes("api/"));
      assert.ok(asked.length > 0, "the page never asked for the libraries");
      for (const url of asked) {
        assert.match(url, /^\/?api\/(?:databases|rules|me|activity\/attention)(?:[/?]|$)/, `asked for more than the libraries: ${url}`);
      }
    });

    test("choosing a library goes to it without asking the server to remember", async (t) => {
      const ctx = await loadApp(app, {
        t, url: "http://localhost:8090/ridge-track/", server: libraries(["ridge-track", "photo_index"]),
      });
      const { server, consoleErrors } = ctx;
      await fromThePill(ctx, "photo_index");
      assert.ok(navigated(consoleErrors), "the page did not go to the chosen library");
      assert.ok(
        !server.urls().some((u) => u.includes("api/databases/select")),
        "the page asked the server to remember the choice"
      );
    });
  });
}
